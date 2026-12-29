"""Small reusable building blocks for the pages."""
import html
import time
from datetime import datetime

import streamlit as st

import database as db
from modules.router_manager import ADAPTERS, RouterError

STATES = {
    "online": ("green", "Online"), "slow": ("yellow", "Slow"),
    "offline": ("red", "Offline"), "unknown": ("muted", "Checking…"),
}


def esc(value):
    """Always escape text that came from the network before putting it in HTML."""
    return html.escape(str(value))


def pill(color, text):
    return f"<span class='pill {color}'><span class='dot'></span>{esc(text)}</span>"


def card(label, value, note="", color="", unit=""):
    return (f"<div class='card'><div class='card-label'>{esc(label)}</div>"
            f"<div class='card-value {color}'>{esc(value)} <small>{esc(unit)}</small></div>"
            f"<div class='card-note'>{esc(note)}</div></div>")


def card_grid(cards):
    st.markdown(f"<div class='grid'>{''.join(cards)}</div>", unsafe_allow_html=True)


def page_title(title, subtitle):
    st.title(title)
    st.caption(subtitle)


def fmt_time(ts):
    return datetime.fromtimestamp(ts).strftime("%d %b %Y, %H:%M:%S") if ts else "—"


def fmt_ago(ts):
    seconds = max(int(time.time() - ts), 0)
    if seconds < 60:
        return f"{seconds}s ago"
    if seconds < 3600:
        return f"{seconds // 60} min ago"
    return f"{seconds // 3600} h ago" if seconds < 86400 else f"{seconds // 86400} d ago"


def fmt_duration(seconds):
    seconds = int(seconds)
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m {secs}s" if minutes else f"{secs}s"


def fmt_num(value, digits=1):
    return "—" if value is None else f"{value:.{digits}f}"


def device_name(d):
    return d["nickname"] or d["hostname"] or "Unnamed device"


def flash(message, kind="success"):
    """Remember a message so it survives the next st.rerun()."""
    st.session_state.flash = (kind, message)


def show_flash():
    if "flash" in st.session_state:
        kind, message = st.session_state.pop("flash")
        getattr(st, kind)(message)


def get_router():
    """Router adapter for this session, or None if not connected."""
    return st.session_state.get("router")


def router_panel():
    """Connection form shared by the WiFi and Security pages."""
    router = get_router()
    if router:
        left, right = st.columns([4, 1])
        left.success(f"Connected: {st.session_state.router_info}")
        if right.button("Disconnect", width="stretch"):
            del st.session_state.router
            st.rerun()
        return router

    with st.expander("Connect to your router", expanded=True):
        kinds = list(ADAPTERS)
        saved = db.get_setting("router_type")
        kind = st.selectbox("Router type", kinds, format_func=lambda k: ADAPTERS[k].label,
                            index=kinds.index(saved) if saved in kinds else 0)
        if kind == "none":
            st.info("Only MikroTik (RouterOS v7) is built in. TP-Link, Huawei, Tenda, OpenWrt "
                    "and others are **not** controlled by NetWatch yet: use your router's own "
                    "web page for WiFi and blocking changes. Monitoring and device discovery "
                    "work with any router.")
            return None
        with st.form("router_login"):
            host = st.text_input("Router address", db.get_setting("router_host"),
                                 placeholder="192.168.88.1")
            user = st.text_input("Router username", db.get_setting("router_user"))
            password = st.text_input("Router password", type="password",
                                     help="Kept in memory for this session only. Never saved.")
            https = st.checkbox("Use HTTPS (recommended)", db.get_setting("router_https") == "1")
            verify = st.checkbox("Verify certificate", db.get_setting("router_verify") == "1")
            if st.form_submit_button("Connect", type="primary"):
                host = host.strip().removeprefix("https://").removeprefix("http://").strip("/")
                if not host or not user.strip() or "/" in host or "@" in host:
                    st.error("Enter the router's address (for example 192.168.88.1) and username.")
                    return None
                adapter = ADAPTERS[kind](host, user.strip(), password, https, verify)
                try:
                    with st.spinner("Connecting…"):
                        info = adapter.test_connection()
                except RouterError as error:
                    st.error(str(error))
                    return None
                for key, value in (("type", kind), ("host", host), ("user", user.strip()),
                                   ("https", int(https)), ("verify", int(verify))):
                    db.set_setting(f"router_{key}", value)
                st.session_state.router, st.session_state.router_info = adapter, info
                st.rerun()
    return None
