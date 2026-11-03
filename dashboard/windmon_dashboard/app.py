"""Entry point: streamlit run windmon_dashboard/app.py"""

from pathlib import Path

# Warm-up: st.dataframe needs pandas/pyarrow. Importing them in the entry script pays
# that cost once on the first page view of any page, instead of a 10+ s stall in the
# middle of the first table page (observed on a small Docker VM).
import pandas  # noqa: F401
import pyarrow  # noqa: F401
import streamlit as st

PAGES = Path(__file__).parent / "pages"

st.set_page_config(page_title="WindMon", page_icon="🌬️", layout="wide")
navigation = st.navigation(
    [
        st.Page(PAGES / "overview.py", title="Übersicht", icon="🏠", default=True),
        st.Page(PAGES / "power_curve.py", title="Power Curve", icon="📈"),
        st.Page(PAGES / "events.py", title="Events & Diagnose", icon="🛠️"),
        st.Page(PAGES / "pipeline.py", title="Pipeline", icon="🔁"),
    ]
)
navigation.run()
