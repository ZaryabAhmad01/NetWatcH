import time
from datetime import datetime

import streamlit as st

import auth
import database as db
from modules import device_scanner, network_monitor
from ui import charts, components as ui
from ui.styles import logo_html

ui.show_flash()


@st.fragment(run_every="5s")
def live_dashboard():
    auth.guard_fragment()
    sample = db.latest_sample()
    state = network_monitor.connection_state(sample, float(db.get_setting("slow_latency_ms")))
    color, label = ui.STATES[state]
    stale_after = max(int(db.get_setting("sample_interval")) * 3, 20)
    router_ok = (sample or {}).get("router_ok")
    router_color, router_text = (("muted", "Router unknown") if router_ok is None else
                                 ("green", "Router reachable") if router_ok else
                                 ("red", "Router unreachable"))

    st.markdown(
        "<div class='hero'><div><div class='hero-title'>" + logo_html(36) + "NetWatch</div>"
        f"<div class='hero-sub'>{datetime.now():%A, %d %B %Y · %H:%M:%S}</div></div>"
        f"<div>{ui.pill(color, 'Internet: ' + label)} &nbsp; "
        f"{ui.pill(router_color, router_text)}</div></div>", unsafe_allow_html=True)
    if st.button("Refresh", icon=":material/refresh:", help="Measure again now"):
        clicked = time.time()
        network_monitor.WAKE.set()
        with st.spinner("Measuring…"):
            while time.time() - clicked < 15:
                newest = db.latest_sample()
                if newest and newest["ts"] > clicked:
                    break
                time.sleep(0.3)
        st.rerun(scope="fragment")

    sample = sample or {}
    if sample.get("note"):
        st.caption(sample["note"])

    devices = db.get_devices()
    scans = db.scan_history()
    tests = db.speed_tests(1)
    last_test = tests[0] if tests else None
    online_count = scans[-1]["online_count"] if scans else None

    def speed_note(column):
        if not last_test:
            return "This computer's live traffic. No speed test yet."
        return f"This computer's live traffic. Last speed test: {last_test[column]:.1f} Mbps"

    ui.card_grid([
        ui.card("Internet status", {"online": "ONLINE", "slow": "ONLINE", "offline": "OFFLINE",
                                    "unknown": "…"}[state],
                "Slow or losing packets" if state == "slow" else
                f"Checked {ui.fmt_ago(sample['ts'])}" if sample else "First check running", color),
        ui.card("Connected devices", "—" if online_count is None else online_count,
                f"Last scan {ui.fmt_ago(scans[-1]['ts'])}" if scans else "Not scanned yet", "blue"),
        ui.card("Download", ui.fmt_num(sample.get("down_mbps"), 2), speed_note("down"), "blue", "Mbps"),
        ui.card("Upload", ui.fmt_num(sample.get("up_mbps"), 2), speed_note("up"), "purple", "Mbps"),
        ui.card("Latency", ui.fmt_num(sample.get("latency"), 1),
                f"Packet loss {ui.fmt_num(sample.get('loss'), 0)}%", "purple", "ms"),
        ui.card("Network uptime", ui.fmt_duration(db.online_streak_seconds(stale_after)),
                "Continuous internet seen by NetWatch", "green"),
    ])

    unknown = [d for d in devices if d["online"] and not d["trusted"]]
    if unknown:
        st.warning(f"{len(unknown)} unrecognised device(s) online. Review them on the Devices page.",
                   icon=":material/warning:")

    rows = db.recent_samples(30)
    history = db.recent_samples(360)
    left, right = st.columns(2)
    with left:
        charts.line_chart("Download traffic · this computer", rows,
                          [("down_mbps", "Download", "blue")], "Mbps", "dash_down")
        charts.line_chart("Network performance · last 6 hours", history,
                          [("latency", "Latency", "green")], "ms", "dash_perf")
    with right:
        charts.line_chart("Upload traffic · this computer", rows,
                          [("up_mbps", "Upload", "purple")], "Mbps", "dash_up")
        charts.line_chart("Device connection history", scans,
                          [("online_count", "Devices online", "yellow")], "devices",
                          "dash_devices", step=True)


live_dashboard()

if st.button("Scan for devices now", icon=":material/radar:", type="primary"):
    try:
        with st.spinner("Scanning your network…"):
            count = device_scanner.scan_network()
        ui.flash(f"Scan finished: {count} device(s) answered.")
    except device_scanner.ScanError as error:
        ui.flash(str(error), "error")
    st.rerun()
