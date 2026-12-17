"""Punto de entrada Streamlit: `streamlit run app.py`."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="GR_VODAFONE · Cancelaciones", page_icon="📶", layout="wide",
                   initial_sidebar_state="expanded")

from gr_vodafone.app_main import main  # noqa: E402

main()
