import streamlit as st

from modules import network_monitor
from modules.router_manager import RouterError
from ui import components as ui

ui.page_title("WiFi management", "Changes are sent to your real router through its official API.")
ui.show_flash()

ssid, why = network_monitor.current_wifi_ssid()
ui.card_grid([ui.card("This computer's WiFi network", ssid or "Not available", why, "blue")])

router = ui.router_panel()
if router is None:
    st.stop()
if "wifi" not in router.capabilities:
    st.info("This router integration does not support WiFi changes.")
    st.stop()

try:
    interfaces = router.list_wifi()
except RouterError as error:
    st.error(str(error))
    st.stop()


@st.dialog("Confirm router change")
def confirm(message, action):
    st.write(message)
    st.warning("Devices on this WiFi may disconnect, including this computer.")
    if st.button("Yes, apply", type="primary"):
        try:
            action()
            ui.flash("The router accepted the change.")
        except RouterError as error:
            ui.flash(str(error), "error")
        st.rerun()


for item in interfaces:
    kind = "Guest / virtual network" if item.is_virtual else "Main network"
    with st.container(border=True):
        st.subheader(item.ssid or "(name set by a router profile)")
        st.markdown(ui.pill("green" if item.enabled else "red",
                            "Enabled" if item.enabled else "Disabled"), unsafe_allow_html=True)
        st.caption(f"{kind} · router interface {item.name}")
        with st.form(f"ssid_{item.id}"):
            new_name = st.text_input("New WiFi name (SSID)", value=item.ssid, max_chars=32)
            if st.form_submit_button("Change name"):
                if new_name and new_name != item.ssid:
                    confirm(f"Rename **{item.name}** to `{new_name}`?",
                            lambda i=item, n=new_name: router.set_ssid(i, n))
                else:
                    st.error("Type a different name first.")
        with st.form(f"pw_{item.id}", clear_on_submit=True):
            first = st.text_input("New WiFi password", type="password", max_chars=63)
            second = st.text_input("Repeat password", type="password", max_chars=63)
            if item.shared_with:
                st.caption(f"⚠️ This password profile is shared: changing it also changes "
                           f"{', '.join(item.shared_with)}.")
            if st.form_submit_button("Change password"):
                if len(first) < 8 or first != second:
                    st.error("Passwords must match and be at least 8 characters.")
                else:
                    confirm(f"Change the password of **{item.name}**?",
                            lambda i=item, p=first: router.set_password(i, p))
        label = "Disable network" if item.enabled else "Enable network"
        if st.button(label, key=f"toggle_{item.id}"):
            confirm(f"{label}: **{item.name}**?",
                    lambda i=item: router.set_enabled(i, not i.enabled))

if not any(i.is_virtual for i in interfaces):
    st.info("No guest (virtual) network exists on this router. Create one in WinBox first; "
            "it will then appear here so you can rename, re-password, enable or disable it.")
