import time

import pandas as pd
import streamlit as st

import auth
import database as db
from modules import device_scanner
from ui import components as ui

ui.page_title("Connected devices", "Devices actually found on your local network.")
ui.show_flash()

with st.expander("Why might a device be missing?"):
    st.markdown(
        "- NetWatch can only see the network **this computer** is on.\n"
        "- **Guest WiFi**, *client/AP isolation* and separate VLANs hide devices.\n"
        "- A sleeping phone may not answer; scan again while its screen is on.\n"
        "- A firewall or antivirus may block ping or name lookups.\n"
        "- Names and types are best guesses. Phones often use a random MAC address.\n"
        "- Networks larger than 254 addresses are only scanned around this computer.")


def do_scan():
    try:
        count = device_scanner.scan_network()
        ui.flash(f"Scan finished: {count} device(s) answered.")
    except device_scanner.ScanError as error:
        ui.flash(str(error), "error")
    except Exception as error:  # e.g. missing permissions
        ui.flash(f"The scan failed: {error}", "error")


a, b, c = st.columns([1.2, 1.2, 1.6], vertical_alignment="bottom")
auto = b.toggle("Auto-scan", help="Only while this page is open.")
every = c.selectbox("Every", [30, 60, 300], index=1, format_func=lambda s: f"{s} seconds",
                    disabled=not auto)
if a.button("Scan network", type="primary", icon=":material/radar:", width="stretch"):
    with st.spinner("Scanning… this takes 10-30 seconds"):
        do_scan()
    st.rerun()


@st.fragment(run_every=f"{every}s" if auto else None)
def device_list():
    auth.guard_fragment()
    scans = db.scan_history(1)
    if auto and (not scans or time.time() - scans[-1]["ts"] >= every - 2):
        do_scan()
        ui.show_flash()
        scans = db.scan_history(1)

    devices = db.get_devices()
    if not devices:
        st.info("No devices yet. Press **Scan network**.")
        return

    online = [d for d in devices if d["online"]]
    unknown = [d for d in online if not d["trusted"]]
    ui.card_grid([
        ui.card("Online", len(online), f"Last scan {ui.fmt_ago(scans[-1]['ts'])}" if scans else "",
                "green"),
        ui.card("Offline", len(devices) - len(online), "Seen before", "red"),
        ui.card("Unknown online", len(unknown), "Not marked as trusted", "yellow"),
    ])
    if unknown:
        st.warning("Unknown device(s) on your network: " +
                   ", ".join(d["ip"] for d in unknown[:8]) +
                   (" …" if len(unknown) > 8 else "") +
                   ". Mark the ones you recognise as trusted below.", icon=":material/warning:")

    s, f, t = st.columns([2, 1, 1])
    search = s.text_input("Search", placeholder="Name, IP or MAC").strip().lower()
    status = f.selectbox("Status", ["All", "Online", "Offline", "Unknown only"])
    types = sorted({d["dtype"] for d in devices})
    dtype = t.selectbox("Type", ["All"] + types)

    shown = [d for d in devices
             if (not search or search in f"{ui.device_name(d)} {d['ip']} {d['mac']}".lower())
             and (status == "All" or (status == "Online" and d["online"])
                  or (status == "Offline" and not d["online"])
                  or (status == "Unknown only" and not d["trusted"]))
             and (dtype == "All" or d["dtype"] == dtype)]
    st.caption(f"Showing {len(shown)} of {len(devices)} devices")
    st.dataframe(pd.DataFrame([{
        "Status": "🟢 Online" if d["online"] else "🔴 Offline",
        "Name": ui.device_name(d), "IP address": d["ip"],
        "MAC address": (d["mac"] or "—") + (" (private)" if device_scanner.is_randomized_mac(d["mac"]) else ""),
        "Type": d["dtype"], "Trusted": "✅" if d["trusted"] else "⚠️ Unknown",
        "First discovered": ui.fmt_time(d["first_seen"]), "Last seen": ui.fmt_time(d["last_seen"]),
    } for d in shown]), hide_index=True, width="stretch")


device_list()

devices = db.get_devices()
if devices:
    st.subheader("Name and trust a device")
    by_key = {d["key"]: d for d in devices}
    key = st.selectbox("Device", list(by_key),
                       format_func=lambda k: f"{by_key[k]['ip']} · {ui.device_name(by_key[k])}")
    with st.form("edit_device"):
        nickname = st.text_input("Friendly name", by_key[key]["nickname"] or "", key=f"nick_{key}")
        trusted = st.checkbox("I recognise and trust this device", bool(by_key[key]["trusted"]),
                              key=f"trust_{key}")
        if st.form_submit_button("Save", type="primary"):
            db.update_device(key, nickname, trusted)
            ui.flash("Device saved.")
            st.rerun()
