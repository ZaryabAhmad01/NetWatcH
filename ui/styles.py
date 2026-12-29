"""Custom CSS for the dark dashboard look."""
import base64

import streamlit as st

import config

CSS = """
<style>
html, body, [class*="st-"] { font-family: "Inter","Segoe UI Variable","Segoe UI",system-ui,sans-serif; }
[data-testid="stIconMaterial"] { font-family: "Material Symbols Rounded" !important; }
[data-testid="stAppViewContainer"] {
  background: radial-gradient(900px 500px at 85% -10%, rgba(139,92,246,.16), transparent),
              radial-gradient(800px 500px at 0% 0%, rgba(59,130,246,.12), transparent), #0B0F1A; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #0E1423; border-right: 1px solid #1F2940; }
.block-container { padding-top: 3.2rem; max-width: 1280px; }
h1,h2,h3 { letter-spacing: -.02em; }
.login-title { text-align:center; }
.login-logo { display:block; margin:0 auto; width:96px; }

.hero { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;
  padding:18px 22px; border-radius:18px; border:1px solid #26314D;
  background:linear-gradient(120deg, rgba(59,130,246,.18), rgba(139,92,246,.18)); }
.hero { margin-bottom:8px; }
.hero-title { display:flex; align-items:center; gap:12px; font-size:1.6rem; font-weight:750; }
.hero-sub { color:#8B95AD; font-size:.9rem; }

.grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); gap:14px; margin:14px 0; }
.card { background:linear-gradient(160deg,#151D31,#111829); border:1px solid #222C46;
  border-radius:16px; padding:18px 20px; transition:transform .15s,border-color .15s; }
.card:hover { transform:translateY(-2px); border-color:#4C5A85; }
.card-label { color:#8B95AD; font-size:.75rem; text-transform:uppercase; letter-spacing:.08em; font-weight:600; }
.card-value { font-size:1.9rem; font-weight:750; margin:4px 0 2px; overflow-wrap:anywhere; }
.card-value small { font-size:.95rem; color:#8B95AD; font-weight:500; }
.card-note { color:#8B95AD; font-size:.8rem; }

.pill { display:inline-flex; align-items:center; gap:8px; padding:6px 14px; border-radius:99px;
  font-weight:650; font-size:.85rem; border:1px solid currentColor; }
.dot { width:9px; height:9px; border-radius:50%; background:currentColor; box-shadow:0 0 10px currentColor; }
.green{color:#22C55E}.red{color:#EF4444}.yellow{color:#FACC15}.blue{color:#60A5FA}
.purple{color:#A78BFA}.muted{color:#8B95AD}

[data-testid="stForm"], [data-testid="stVerticalBlockBorderWrapper"] { border-radius:16px; }
.stButton button { font-weight:600; }
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


def logo_html(width, css_class=""):
    """The logo as an inline <img>, so it can sit inside custom HTML."""
    if not config.LOGO_PATH.exists():
        return ""
    data = base64.b64encode(config.LOGO_PATH.read_bytes()).decode()
    return f"<img class='{css_class}' width='{width}' alt='NetWatch logo' src='data:image/png;base64,{data}'>"
