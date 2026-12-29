"""Speed test against Cloudflare's public endpoints. Runs only when asked."""
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

import config

DURATION = 8   # seconds for each of the download and upload phases
STREAMS = 4    # parallel connections
HEADERS = {"User-Agent": "NetWatch/1.0"}


class SpeedTestError(Exception):
    pass


def _ping():
    with requests.Session() as session:
        times = []
        for _ in range(6):
            start = time.perf_counter()
            session.get(f"{config.SPEEDTEST_URL}/__down", params={"bytes": 0},
                        headers=HEADERS, timeout=10).raise_for_status()
            times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times[1:])  # first request includes connection setup


def _measure(worker):
    """Run `worker` in parallel; return (Mbps, total bytes)."""
    total = [0]
    errors = []
    lock = threading.Lock()
    start = time.perf_counter()
    deadline = start + DURATION

    def add(amount):
        with lock:
            total[0] += amount

    def safe():
        try:
            with requests.Session() as session:
                worker(session, add, deadline)
        except requests.RequestException as error:
            errors.append(error)

    with ThreadPoolExecutor(STREAMS) as pool:
        for _ in range(STREAMS):
            pool.submit(safe)
    elapsed = time.perf_counter() - start
    if total[0] == 0:
        raise errors[0] if errors else SpeedTestError("No data was transferred.")
    return total[0] * 8 / elapsed / 1e6, total[0]


def _download(session, add, deadline):
    while time.perf_counter() < deadline:
        with session.get(f"{config.SPEEDTEST_URL}/__down", params={"bytes": 10_000_000},
                         headers=HEADERS, stream=True, timeout=10) as response:
            response.raise_for_status()
            for chunk in response.iter_content(65536):
                add(len(chunk))
                if time.perf_counter() >= deadline:
                    return


def _upload(session, add, deadline):
    size = 100_000
    while time.perf_counter() < deadline:
        start = time.perf_counter()
        session.post(f"{config.SPEEDTEST_URL}/__up", data=bytes(size),
                     headers=HEADERS, timeout=30).raise_for_status()
        add(size)
        if time.perf_counter() - start < 0.5:  # fast line: send bigger blocks
            size = min(size * 2, 8_000_000)


def run_speed_test(progress=lambda fraction, text: None):
    """Return {'ping', 'down', 'up', 'data_mb'} or raise SpeedTestError."""
    try:
        progress(0.05, "Measuring ping…")
        latency = _ping()
        progress(0.2, "Testing download…")
        down, down_bytes = _measure(_download)
        progress(0.6, "Testing upload…")
        up, up_bytes = _measure(_upload)
        progress(1.0, "Done")
    except requests.HTTPError as error:
        code = error.response.status_code
        hint = " Too many tests; wait a few minutes." if code == 429 else ""
        raise SpeedTestError(f"The test server returned error {code}.{hint}") from error
    except requests.RequestException as error:
        raise SpeedTestError("Could not reach the speed test server. Check your internet "
                             "connection, firewall or proxy.") from error
    return {"ping": latency, "down": down, "up": up, "data_mb": (down_bytes + up_bytes) / 1e6}
