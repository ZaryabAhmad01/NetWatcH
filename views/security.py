import pandas as pd
import streamlit as st

import database as db
from modules import network_monitor
from modules.device_scanner import normalize_mac
from modules.router_manager import RouterError
from ui import components as ui

ui.page_title("Device security", "Spot unknown devices and block them at the router.")
ui.show_flash()

router = ui.router_panel()
can_block = router is not None and "block" in router.capabilities
blocked = set()
if can_block:
    try:
        blocked = router.list_blocked()
    except RouterError as error:
        st.error(str(error))
        can_block = False
if not can_block:
    st.info("Blocking is unavailable until a supported router is connected. "
            "NetWatch does not fake it.")

devices = db.get_devices()
unknown = [d for d in devices if d["online"] and not d["trusted"]]
if unknown:
    st.warning(f"{len(unknown)} unknown device(s) online.", icon=":material/warning:")

# Devices that must never be blocked from here.
interface = network_monitor.active_interface()
own_mac = normalize_mac(interface[3]) if interface else ""


@st.dialog("Confirm")
def confirm(device, block):
    verb = "Block" if block else "Unblock"
    st.write(f"{verb} **{device['ip']}** (`{device['mac']}`)?")
    if block:
        st.warning("A firewall rule will stop this device reaching the internet through the "
                   "router. It can stay on the WiFi and talk to local devices.")
    if st.button(f"Yes, {verb.lower()}", type="primary"):
        try:
            warning = router.block(device["mac"]) if block else router.unblock(device["mac"])
            db.add_event(device["key"], device["ip"], "blocked" if block else "unblocked")
            ui.flash(warning or f"Device {verb.lower()}ed on the router.",
                     "warning" if warning else "success")
        except RouterError as error:
            ui.flash(str(error), "error")
        st.rerun()


st.subheader("Devices")
if not devices and not blocked:
    st.info("Nothing to show yet. Scan the network on the Devices page.")

known_macs = {d["mac"] for d in devices}
# Also list blocked devices that no scan has seen, so they can be unblocked.
extra = [{"key": mac, "mac": mac, "ip": "—", "online": 0, "trusted": 0, "nickname": "",
          "hostname": "Blocked device", "dtype": "Unknown"} for mac in blocked - known_macs]

for d in devices + extra:
    with st.container(border=True):
        info, status, action = st.columns([4, 2, 1.3], vertical_alignment="center")
        info.text(f"{ui.device_name(d)}\n{d['ip']}  ·  {d['mac'] or 'no MAC'}")
        is_blocked = d["mac"] in blocked
        badge = (("red", "Blocked") if is_blocked else
                 ("green", "Online") if d["online"] else ("muted", "Offline"))
        trust = "" if d["trusted"] else " " + ui.pill("yellow", "Unknown")
        status.markdown(ui.pill(*badge) + trust, unsafe_allow_html=True)
        protected = d["mac"] == own_mac or d["dtype"] in ("Router / Gateway", "This computer")
        if protected:
            action.caption("Protected")
        elif action.button("Unblock" if is_blocked else "Block", key=f"b_{d['key']}",
                           disabled=not can_block or not d["mac"], width="stretch"):
            confirm(d, not is_blocked)

st.subheader("Access history")
events = db.device_events()
if events:
    frame = pd.DataFrame(events)
    frame["ts"] = frame["ts"].map(ui.fmt_time)
    frame = frame[["ts", "device", "ip", "event", "detail"]]
    frame.columns = ["Time", "Device", "IP address", "Event", "Detail"]
    st.dataframe(frame, hide_index=True, width="stretch")
    st.caption("Connect and disconnect events are detected when a scan runs.")
else:
    st.caption("No events yet.")
