"""Real network measurements: ping, gateway, traffic counters, and the collector."""
import logging
import platform
import re
import socket
import struct
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import psutil

import config
import database as db

WINDOWS = platform.system() == "Windows"
MAC_OS = platform.system() == "Darwin"
# Stops black console windows flashing up on Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
# Set this to make the collector measure immediately (the Refresh button does).
WAKE = threading.Event()


def run_command(args, timeout=10):
    """Run a system command and return its text output ('' if it fails)."""
    try:
        result = subprocess.run(args, capture_output=True, timeout=timeout,
                                creationflags=NO_WINDOW)
        return result.stdout.decode(errors="replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_ping(output, count):
    """Return (average latency in ms or None, packet loss %).

    Reply lines always contain 'TTL=' on every Windows language, so we count those.
    """
    times = []
    for line in output.splitlines():
        if "ttl=" not in line.lower():
            continue
        match = re.search(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*(?:ms|мс)", line, re.IGNORECASE)
        if match:
            times.append(float(match.group(1).replace(",", ".")))
    loss = max(0.0, 100.0 * (count - len(times)) / count)
    return (sum(times) / len(times) if times else None), loss


def ping(host, count=1, timeout_s=1):
    if WINDOWS:
        args = ["ping", "-4", "-n", str(count), "-w", str(int(timeout_s * 1000)), host]
    elif MAC_OS:
        args = ["ping", "-c", str(count), "-W", str(int(timeout_s * 1000)), host]
    else:
        args = ["ping", "-c", str(count), "-W", str(int(timeout_s)), host]
    return parse_ping(run_command(args, timeout=count * (timeout_s + 1) + 3), count)


def tcp_latency(host, port, timeout_s=2, refused_counts=False):
    """Time a TCP connection; a fallback for networks that block ping."""
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            pass
    except ConnectionRefusedError:
        if not refused_counts:  # "refused" still proves the router is there
            return None
    except OSError:
        return None
    return (time.perf_counter() - start) * 1000


def check_internet():
    """Return (online, latency_ms, loss_percent, note)."""
    for target in config.PING_TARGETS:
        latency, loss = ping(target, count=3)
        if latency is not None:
            return True, latency, loss, ""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        latency = tcp_latency(host, port)
        if latency is not None:
            return True, latency, None, "Ping blocked; latency measured with TCP"
    return False, None, 100.0, "No reply from any test server"


def get_gateway():
    """Return the router's IP address (default gateway), or None."""
    try:
        if WINDOWS:
            best = None
            for line in run_command(["route", "print", "-4", "0.0.0.0"]).splitlines():
                parts = line.split()
                if len(parts) == 5 and parts[0] == parts[1] == "0.0.0.0" \
                        and re.fullmatch(r"[\d.]+", parts[2]) and parts[4].isdigit():
                    if best is None or int(parts[4]) < best[0]:
                        best = (int(parts[4]), parts[2])
            return best[1] if best else None
        if MAC_OS:
            match = re.search(r"gateway: ([\d.]+)", run_command(["route", "-n", "get", "default"]))
            return match.group(1) if match else None
        with open("/proc/net/route", encoding="ascii") as handle:
            for line in handle.readlines()[1:]:
                fields = line.split()
                if fields[1] == "00000000":
                    return socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
    except (OSError, ValueError, IndexError):
        pass
    return None


def local_ip():
    """IP address of the network card used to reach the internet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))  # sends nothing, only picks a route
            return sock.getsockname()[0]
    except OSError:
        return None


def active_interface():
    """Return (name, ip, netmask, mac) of the active adapter, or None."""
    ip = local_ip()
    for name, addresses in psutil.net_if_addrs().items():
        ipv4 = next((a for a in addresses if a.family == socket.AF_INET
                     and (a.address == ip if ip else not a.address.startswith(("127.", "169.254.")))),
                    None)
        if ipv4:
            mac = next((a.address for a in addresses if a.family == psutil.AF_LINK), "")
            return name, ipv4.address, ipv4.netmask or "255.255.255.0", mac
    return None


def check_router(gateway):
    """Return True/False, or None if no gateway could be detected."""
    if not gateway:
        return None
    if ping(gateway)[0] is not None:
        return True
    return any(tcp_latency(gateway, port, 1, refused_counts=True) is not None
               for port in (80, 443, 53))


def current_wifi_ssid():
    """Return (ssid or None, explanation) for the WiFi this computer is using."""
    if WINDOWS:
        output = run_command(["netsh", "wlan", "show", "interfaces"])
        match = re.search(r"^\s*SSID\s*:\s*(.+?)\s*$", output, re.MULTILINE)
        if match:
            return match.group(1), ""
        return None, ("Windows did not report a WiFi name. You may be using a cable, or "
                      "Windows 11 needs Location services turned on "
                      "(Settings > Privacy & security > Location).")
    if MAC_OS:
        return None, "Reading the WiFi name is not supported on macOS."
    output = run_command(["iwgetid", "-r"]).strip()
    return (output, "") if output else (None, "Not connected by WiFi, or 'iwgetid' is not installed.")


def connection_state(sample, slow_ms):
    """Turn a sample into ('online'|'slow'|'offline'|'unknown')."""
    if sample is None:
        return "unknown"
    if not sample["online"]:
        return "offline"
    if (sample["latency"] or 0) > slow_ms or (sample["loss"] or 0) > 0:
        return "slow"
    return "online"


class Collector(threading.Thread):
    """Background thread that saves one measurement every few seconds."""

    def __init__(self):
        super().__init__(daemon=True, name="netwatch-collector")
        self._previous = None  # (time, interface, bytes received, bytes sent)

    def traffic(self):
        """Mbps used by THIS computer's active adapter since the last call."""
        interface = active_interface()
        counters = psutil.net_io_counters(pernic=True)
        if not interface or interface[0] not in counters:
            self._previous = None
            return None, None
        now, name, c = time.time(), interface[0], counters[interface[0]]
        previous, self._previous = self._previous, (now, name, c.bytes_recv, c.bytes_sent)
        if not previous or previous[1] != name:
            return None, None
        seconds = max(now - previous[0], 0.001)
        down = max(c.bytes_recv - previous[2], 0) * 8 / seconds / 1e6
        up = max(c.bytes_sent - previous[3], 0) * 8 / seconds / 1e6
        return down, up

    def sample(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            internet = pool.submit(check_internet)
            router = pool.submit(lambda: check_router(get_gateway()))
            online, latency, loss, note = internet.result()
            router_ok = router.result()
        down, up = self.traffic()
        db.add_sample({
            "ts": time.time(), "online": int(online),
            "router_ok": None if router_ok is None else int(router_ok),
            "latency": latency, "loss": loss,
            "down_mbps": down, "up_mbps": up, "note": note,
        })

    def run(self):
        last_prune = 0
        while True:
            started = time.time()
            interval = 5
            try:
                interval = max(int(db.get_setting("sample_interval")), 3)
                self.sample()
                if started - last_prune > 3600:
                    db.prune_history(int(db.get_setting("retention_days")))
                    last_prune = started
            except Exception:  # never let one bad reading stop monitoring
                logging.exception("Monitoring sample failed")
            WAKE.wait(max(interval - (time.time() - started), 1))
            WAKE.clear()
