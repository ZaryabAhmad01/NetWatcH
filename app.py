"""NetWatch entry point. Start with:  streamlit run app.py"""
import streamlit as st

import auth
import config
import database as db
from modules import network_monitor
from ui.styles import inject_css

st.set_page_config(
    page_title=config.APP_NAME,
    page_icon=str(config.LOGO_PATH) if config.LOGO_PATH.exists() else "📡",
    layout="wide",
)
inject_css()

try:
    db.init_db()
except Exception as error:  # e.g. folder is read-only
    st.error(f"Could not create the database in {config.DATA_DIR}: {error}")
    st.stop()

auth.require_login()  # stops here until the admin is signed in


@st.cache_resource
def start_collector():
    """One background monitoring thread for the whole app (not one per tab)."""
    collector = network_monitor.Collector()
    collector.start()
    return collector


start_collector()

pages = {
    "Overview": [
        st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
        st.Page("views/monitoring.py", title="Monitoring", icon=":material/monitor_heart:"),
        st.Page("views/speedtest.py", title="Speed test", icon=":material/speed:"),
    ],
    "Network": [
        st.Page("views/devices.py", title="Devices", icon=":material/devices:"),
        st.Page("views/wifi_settings.py", title="WiFi", icon=":material/wifi:"),
        st.Page("views/security.py", title="Security", icon=":material/shield:"),
    ],
    "System": [
        st.Page("views/settings.py", title="Settings", icon=":material/settings:"),
    ],
}
page = st.navigation(pages)

if config.LOGO_PATH.exists():
    st.logo(str(config.LOGO_PATH), size="large")
with st.sidebar:
    st.caption(f"Signed in as **{st.session_state.user}**")
    st.button("Log out", icon=":material/logout:", on_click=auth.logout, width="stretch")

page.run()
