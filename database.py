"""All SQLite access lives here, so the rest of the app never writes SQL."""
import sqlite3
import time
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS admins (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    failed_count  INTEGER NOT NULL DEFAULT 0,
    locked_until  REAL NOT NULL DEFAULT 0,
    created_at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS devices (
    key        TEXT PRIMARY KEY,          -- MAC address (or ip:x.x.x.x)
    ip         TEXT NOT NULL,
    mac        TEXT,
    hostname   TEXT,
    nickname   TEXT,
    dtype      TEXT,
    network    TEXT,
    online     INTEGER NOT NULL DEFAULT 0,
    trusted    INTEGER NOT NULL DEFAULT 0,
    first_seen REAL NOT NULL,
    last_seen  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS device_events (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     REAL NOT NULL,
    key    TEXT NOT NULL,
    ip     TEXT,
    event  TEXT NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS scan_history (
    ts           REAL PRIMARY KEY,
    network      TEXT,
    online_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS samples (
    ts        REAL PRIMARY KEY,
    online    INTEGER NOT NULL,
    router_ok INTEGER,
    latency   REAL,
    loss      REAL,
    down_mbps REAL,
    up_mbps   REAL,
    note      TEXT
);
CREATE TABLE IF NOT EXISTS speed_tests (
    ts      REAL PRIMARY KEY,
    down    REAL,
    up      REAL,
    ping    REAL,
    data_mb REAL
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@contextmanager
def connect():
    """Open a connection, commit on success, and always close it."""
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create the database and tables on first launch (safe to call often)."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")  # readers don't block the writer
        conn.executescript(SCHEMA)


def query(sql, params=()):
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def execute(sql, params=()):
    with connect() as conn:
        return conn.execute(sql, params).rowcount


# ---------- settings ----------
def get_setting(key):
    rows = query("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else config.DEFAULT_SETTINGS.get(key, "")


def set_setting(key, value):
    execute("INSERT INTO settings(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))


# ---------- monitoring ----------
def add_sample(s):
    execute("INSERT OR REPLACE INTO samples VALUES (:ts,:online,:router_ok,:latency,"
            ":loss,:down_mbps,:up_mbps,:note)", s)


def recent_samples(minutes):
    return query("SELECT * FROM samples WHERE ts>=? ORDER BY ts",
                 (time.time() - minutes * 60,))


def latest_sample():
    rows = query("SELECT * FROM samples ORDER BY ts DESC LIMIT 1")
    return rows[0] if rows else None


def online_streak_seconds(max_gap):
    """How long the internet has been continuously online, as seen by NetWatch.

    A gap longer than `max_gap` seconds (app closed, PC asleep) resets the count,
    because we cannot know what happened while we were not watching.
    """
    latest = latest_sample()
    if not latest or not latest["online"] or time.time() - latest["ts"] > max_gap:
        return 0
    with connect() as conn:
        last_offline = conn.execute(
            "SELECT MAX(ts) FROM samples WHERE online=0").fetchone()[0] or 0
        gap = conn.execute(
            "SELECT MAX(ts) FROM (SELECT ts, ts - LAG(ts) OVER (ORDER BY ts) AS gap "
            "FROM samples) WHERE gap > ?", (max_gap,)).fetchone()[0] or 0
        start = conn.execute(
            "SELECT MIN(ts) FROM samples WHERE ts > ? AND ts >= ?",
            (last_offline, gap)).fetchone()[0]
    return latest["ts"] - start if start else 0


def prune_history(days):
    cutoff = time.time() - days * 86400
    execute("DELETE FROM samples WHERE ts<?", (cutoff,))
    execute("DELETE FROM scan_history WHERE ts<?", (cutoff,))
    execute("DELETE FROM device_events WHERE ts<?", (cutoff,))


# ---------- devices ----------
def record_scan(found, network):
    """Save scan results and log devices that appeared or disappeared."""
    now = time.time()
    with connect() as conn:
        known = {r["key"]: dict(r) for r in conn.execute("SELECT * FROM devices")}

        def log(key, ip, event, detail=""):
            conn.execute("INSERT INTO device_events(ts,key,ip,event,detail) "
                         "VALUES(?,?,?,?,?)", (now, key, ip, event, detail))

        for d in found:
            old = known.get(d["key"])
            if old is None:
                # The router and this computer are trusted automatically.
                trusted = int(d["dtype"] in ("Router / Gateway", "This computer"))
                conn.execute(
                    "INSERT INTO devices(key,ip,mac,hostname,dtype,network,online,"
                    "trusted,first_seen,last_seen) VALUES(?,?,?,?,?,?,1,?,?,?)",
                    (d["key"], d["ip"], d["mac"], d["hostname"], d["dtype"],
                     network, trusted, now, now))
                log(d["key"], d["ip"], "discovered")
                continue
            if not old["online"]:
                log(d["key"], d["ip"], "connected")
            if old["ip"] != d["ip"]:
                log(d["key"], d["ip"], "ip changed", f"was {old['ip']}")
            conn.execute(
                "UPDATE devices SET ip=?, hostname=COALESCE(NULLIF(?,''),hostname), "
                "dtype=?, network=?, online=1, last_seen=? WHERE key=?",
                (d["ip"], d["hostname"], d["dtype"], network, now, d["key"]))

        seen = {d["key"] for d in found}
        for key, old in known.items():
            if old["online"] and key not in seen:
                conn.execute("UPDATE devices SET online=0 WHERE key=?", (key,))
                log(key, old["ip"], "disconnected")
        conn.execute("INSERT OR REPLACE INTO scan_history VALUES(?,?,?)",
                     (now, network, len(found)))


def get_devices():
    return query("SELECT * FROM devices ORDER BY online DESC, ip")


def update_device(key, nickname, trusted):
    execute("UPDATE devices SET nickname=?, trusted=? WHERE key=?",
            (nickname.strip()[:60], int(trusted), key))


def add_event(key, ip, event, detail=""):
    execute("INSERT INTO device_events(ts,key,ip,event,detail) VALUES(?,?,?,?,?)",
            (time.time(), key, ip, event, detail))


def device_events(limit=300):
    return query(
        "SELECT e.ts, e.event, e.ip, e.detail, "
        "COALESCE(NULLIF(d.nickname,''), NULLIF(d.hostname,''), NULLIF(d.mac,''), e.ip) AS device "
        "FROM device_events e LEFT JOIN devices d ON d.key=e.key "
        "ORDER BY e.id DESC LIMIT ?", (limit,))


def scan_history(limit=200):
    return query("SELECT * FROM (SELECT * FROM scan_history ORDER BY ts DESC LIMIT ?) "
                 "ORDER BY ts", (limit,))


# ---------- speed tests ----------
def add_speed_test(r):
    execute("INSERT INTO speed_tests VALUES(?,?,?,?,?)",
            (time.time(), r["down"], r["up"], r["ping"], r["data_mb"]))


def speed_tests(limit=100):
    return query("SELECT * FROM speed_tests ORDER BY ts DESC LIMIT ?", (limit,))
