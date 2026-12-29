import streamlit as st

import auth
import database as db
from ui import components as ui

ui.page_title("Settings", "Monitoring, security and your account.")
ui.show_flash()

with st.form("general"):
    st.subheader("Monitoring")
    interval = st.number_input("Seconds between measurements", 3, 60,
                               int(db.get_setting("sample_interval")))
    slow = st.number_input("Latency considered slow (ms)", 20, 2000,
                           int(db.get_setting("slow_latency_ms")))
    days = st.number_input("Keep history for (days)", 1, 90, int(db.get_setting("retention_days")))
    session = st.number_input("Log out after inactivity (minutes)", 5, 480,
                              int(db.get_setting("session_minutes")))
    if st.form_submit_button("Save settings", type="primary"):
        for key, value in (("sample_interval", interval), ("slow_latency_ms", slow),
                           ("retention_days", days), ("session_minutes", session)):
            db.set_setting(key, value)
        ui.flash("Settings saved.")
        st.rerun()

with st.form("password", clear_on_submit=True):
    st.subheader("Change admin password")
    current = st.text_input("Current password", type="password")
    new = st.text_input("New password", type="password")
    again = st.text_input("Repeat new password", type="password")
    if st.form_submit_button("Change password"):
        ok, message = auth.change_password(st.session_state.user, current, new, again)
        (st.success if ok else st.error)(message)

with st.container(border=True):
    st.subheader("Clear history")
    sure = st.checkbox("Delete monitoring, device and speed test history (accounts are kept)")
    if st.button("Delete history", disabled=not sure):
        for table in ("samples", "devices", "device_events", "scan_history", "speed_tests"):
            db.execute(f"DELETE FROM {table}")
        ui.flash("History deleted.")
        st.rerun()
