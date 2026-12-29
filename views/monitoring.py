import pandas as pd
import streamlit as st

import auth
import database as db
from modules import network_monitor
from ui import charts, components as ui

ui.page_title("Network monitoring", "Real measurements taken by this computer while NetWatch runs.")

RANGES = {"15 minutes": 15, "1 hour": 60, "6 hours": 360, "24 hours": 1440, "7 days": 10080}
left, right = st.columns([3, 1])
window = left.segmented_control("Time range", list(RANGES), default="15 minutes") or "15 minutes"
live = right.toggle("Live refresh", value=True)


@st.fragment(run_every="5s" if live else None)
def monitor():
    auth.guard_fragment()
    rows = db.recent_samples(RANGES[window])
    if not rows:
        st.info("Waiting for the first measurement (a few seconds)…")
        return
    last = rows[-1]
    state = network_monitor.connection_state(last, float(db.get_setting("slow_latency_ms")))
    color, label = ui.STATES[state]
    latencies = [r["latency"] for r in rows if r["latency"] is not None]
    losses = [r["loss"] for r in rows if r["loss"] is not None]
    availability = 100 * sum(r["online"] for r in rows) / len(rows)
    router = {None: ("Unknown", "muted"), 1: ("Reachable", "green"), 0: ("Unreachable", "red")}
    interval = max(int(db.get_setting("sample_interval")) * 3, 20)

    ui.card_grid([
        ui.card("Internet", label, f"Checked {ui.fmt_ago(last['ts'])}", color),
        ui.card("Router", router[last["router_ok"]][0],
                network_monitor.get_gateway() or "No gateway found", router[last["router_ok"]][1]),
        ui.card("Average latency", ui.fmt_num(sum(latencies) / len(latencies) if latencies else None, 0),
                "Over selected range", "purple", "ms"),
        ui.card("Packet loss", ui.fmt_num(sum(losses) / len(losses) if losses else None),
                "Average over selected range", "yellow", "%"),
        ui.card("Availability", f"{availability:.1f}", "Of measured samples", "blue", "%"),
        ui.card("Uptime", ui.fmt_duration(db.online_streak_seconds(interval)),
                "Current online streak", "green"),
    ])
    st.caption("ℹ️ Traffic figures are for **this computer's** network adapter only. They are not "
               "the total traffic of your router or of other devices.")
    charts.line_chart("Traffic · this computer", rows,
                      [("down_mbps", "Download", "blue"), ("up_mbps", "Upload", "purple")],
                      "Mbps", "mon_traffic")
    a, b = st.columns(2)
    with a:
        charts.line_chart("Ping latency", rows, [("latency", "Latency", "green")], "ms", "mon_lat")
    with b:
        charts.line_chart("Packet loss", rows, [("loss", "Loss", "red")], "%", "mon_loss")

    with st.expander("Raw measurements (newest first)"):
        frame = pd.DataFrame(reversed(rows[-200:]))
        frame["ts"] = frame["ts"].map(ui.fmt_time)
        st.dataframe(frame, hide_index=True, width="stretch")


monitor()
