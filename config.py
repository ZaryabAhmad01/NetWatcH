"""Central place for constants and default settings. Safe to edit."""
from pathlib import Path

APP_NAME = "NetWatch"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "netwatch.db"
LOGO_PATH = BASE_DIR / "assets" / "logo.png"

# Public servers used to decide whether the internet is reachable.
PING_TARGETS = ["1.1.1.1", "8.8.8.8"]

# Speed test server (Cloudflare's public speed test endpoints, no API key).
SPEEDTEST_URL = "https://speed.cloudflare.com"

# Defaults for values that can be changed on the Settings page.
DEFAULT_SETTINGS = {
    "sample_interval": "5",      # seconds between monitoring samples
    "slow_latency_ms": "150",    # above this the connection counts as "slow"
    "retention_days": "7",       # how long monitoring history is kept
    "session_minutes": "30",     # automatic logout after inactivity
    "router_type": "none",
    "router_host": "",
    "router_user": "",
    "router_https": "1",
    "router_verify": "0",
}

COLORS = {
    "green": "#22C55E",
    "red": "#EF4444",
    "yellow": "#FACC15",
    "blue": "#3B82F6",
    "purple": "#8B5CF6",
    "muted": "#8B95AD",
}

MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 300
MIN_PASSWORD_LENGTH = 8
