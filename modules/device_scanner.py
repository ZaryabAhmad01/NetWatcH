"""Find devices on the local network using ping and the ARP/neighbour table.

No administrator rights or extra drivers are needed.
"""
import csv
import io
import ipaddress
import re
import socket
import threading
from concurrent.futures import ThreadPoolExecutor, wait

import database as db
from modules import network_monitor as net

_scan_lock = threading.Lock()


class ScanError(Exception):
    pass


def normalize_mac(mac):
    """Return AA:BB:CC:DD:EE:FF, or '' for invalid, broadcast and multicast."""
    parts = re.split(r"[:-]", (mac or "").strip())
    if len(parts) != 6:
        return ""
    try:
        numbers = [int(p, 16) for p in parts]
    except ValueError:
        return ""
    if numbers[0] & 1 or not any(numbers) or any(n > 255 for n in numbers):
        return ""
    return ":".join(f"{n:02X}" for n in numbers)


def is_randomized_mac(mac):
    """Phones often use a random 'private' MAC; this bit marks those."""
    return bool(mac) and bool(int(mac[:2], 16) & 0x02)


def parse_windows_neighbors(text):
    """Parse 'Get-NetNeighbor | ConvertTo-Csv' output into {ip: (mac, state)}."""
    table = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        mac = normalize_mac(row.get("LinkLayerAddress"))
        if mac:
            table[row.get("IPAddress")] = (mac, (row.get("State") or "").lower())
    return table


def neighbor_table():
    """Return {ip: (mac, state)} from the operating system."""
    table = {}
    if net.WINDOWS:
        table = parse_windows_neighbors(net.run_command(
            ["powershell", "-NoProfile", "-Command",
             "Get-NetNeighbor -AddressFamily IPv4 | Select-Object IPAddress,"
             "LinkLayerAddress,State | ConvertTo-Csv -NoTypeInformation"], timeout=20))
    elif not net.MAC_OS:
        for line in net.run_command(["ip", "-4", "neigh"]).splitlines():
            match = re.match(r"(\S+) .*lladdr (\S+) .*?(\w+)$", line)
            if match and normalize_mac(match.group(2)):
                table[match.group(1)] = (normalize_mac(match.group(2)), match.group(3).lower())
    if not table:  # fallback that works on Windows, macOS and Linux
        for ip, mac in re.findall(r"(\d+\.\d+\.\d+\.\d+)\)?\s+(?:at\s+)?([0-9a-fA-F:-]{11,17})",
                                  net.run_command(["arp", "-a"])):
            if normalize_mac(mac):
                table[ip] = (normalize_mac(mac), "unknown")
    return table


def get_scan_network():
    """Return (network, interface info). Large networks are limited to a /24."""
    interface = net.active_interface()
    if not interface:
        raise ScanError("No active network connection was found.")
    _, ip, netmask, _ = interface
    if not ipaddress.ip_address(ip).is_private:
        raise ScanError(f"{ip} is not a private home/office address, so NetWatch will not scan it.")
    network = ipaddress.ip_network(f"{ip}/{netmask}", strict=False)
    if network.prefixlen < 24:
        network = ipaddress.ip_network(f"{ip}/24", strict=False)
    return network, interface


def resolve_names(ips, timeout=4):
    """Look up device names; slow or missing names are simply left empty."""
    def lookup(ip):
        try:
            return socket.gethostbyaddr(ip)[0]
        except OSError:
            return ""
    pool = ThreadPoolExecutor(max_workers=32)
    futures = {pool.submit(lookup, ip): ip for ip in ips}
    done, _ = wait(futures, timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)
    return {futures[f]: f.result() for f in done}


def guess_type(ip, hostname, gateway, own_ip):
    """Best-effort guess from the name. It can be wrong or unknown."""
    if ip == gateway:
        return "Router / Gateway"
    if ip == own_ip:
        return "This computer"
    name = hostname.lower()
    for dtype, words in (
        ("Phone / Tablet", ("iphone", "ipad", "android", "galaxy", "redmi", "pixel", "oneplus", "huawei-p")),
        ("Computer", ("desktop-", "laptop", "macbook", "imac", "-pc", "thinkpad")),
        ("Printer", ("printer", "epson", "canon", "brother", "laserjet", "officejet")),
        ("TV / Media", ("tv", "chromecast", "roku", "firestick", "bravia")),
        ("Games console", ("playstation", "xbox", "nintendo")),
    ):
        if any(word in name for word in words):
            return dtype
    return "Unknown"


def scan_network():
    """Scan, save the results, and return how many devices answered."""
    if not _scan_lock.acquire(blocking=False):
        raise ScanError("A scan is already running.")
    try:
        network, (_, own_ip, _, own_mac) = get_scan_network()
        gateway = net.get_gateway()
        hosts = [str(h) for h in network.hosts()]
        with ThreadPoolExecutor(max_workers=64) as pool:
            replies = dict(zip(hosts, pool.map(lambda h: net.ping(h)[0] is not None, hosts)))
        neighbors = neighbor_table()

        # Online = answered ping, or just answered ARP ("reachable").
        # Old cached ("stale") entries are NOT counted as online.
        online = {ip for ip in hosts
                  if replies[ip] or neighbors.get(ip, ("", ""))[1] == "reachable"}
        online.add(own_ip)
        names = resolve_names(online)
        names[own_ip] = socket.gethostname()

        found = []
        for ip in sorted(online, key=ipaddress.ip_address):
            mac = normalize_mac(own_mac) if ip == own_ip else neighbors.get(ip, ("", ""))[0]
            hostname = names.get(ip, "")
            found.append({"key": mac or f"ip:{ip}", "ip": ip, "mac": mac, "hostname": hostname,
                          "dtype": guess_type(ip, hostname, gateway, own_ip)})
        db.record_scan(found, str(network))
        return len(found)
    finally:
        _scan_lock.release()
