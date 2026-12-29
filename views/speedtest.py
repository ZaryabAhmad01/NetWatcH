import pandas as pd
import streamlit as st

import database as db
from modules import speed_test
from ui import charts, components as ui

ui.page_title("Internet speed test", "Runs only when you press the button. Uses Cloudflare's servers.")
ui.show_flash()
st.caption("A test takes about 20 seconds and uses real data: from a few MB on slow lines to "
           "hundreds of MB on fast ones. Take care on metered connections.")

if st.button("Run speed test", type="primary", icon=":material/speed:"):
    bar = st.progress(0.0, "Starting…")
    try:
        result = speed_test.run_speed_test(lambda fraction, text: bar.progress(fraction, text))
        db.add_speed_test(result)
        ui.flash(f"Test finished. {result['data_mb']:.0f} MB of data used.")
    except speed_test.SpeedTestError as error:
        ui.flash(str(error), "error")
    st.rerun()

tests = db.speed_tests()
last = tests[0] if tests else {}
note = ui.fmt_time(last.get("ts")) if last else "No test yet"
ui.card_grid([
    ui.card("Download", ui.fmt_num(last.get("down")), note, "blue", "Mbps"),
    ui.card("Upload", ui.fmt_num(last.get("up")), note, "purple", "Mbps"),
    ui.card("Ping", ui.fmt_num(last.get("ping"), 0), "HTTP round trip to the test server", "green", "ms"),
])

if tests:
    ordered = list(reversed(tests))
    charts.line_chart("Speed history", ordered,
                      [("down", "Download", "blue"), ("up", "Upload", "purple")], "Mbps",
                      "speed_history", fill=False)
    frame = pd.DataFrame(tests)
    frame["ts"] = frame["ts"].map(ui.fmt_time)
    frame.columns = ["Time", "Download (Mbps)", "Upload (Mbps)", "Ping (ms)", "Data used (MB)"]
    st.dataframe(frame.round(1), hide_index=True, width="stretch")
