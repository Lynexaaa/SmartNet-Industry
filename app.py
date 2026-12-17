"""Run the Streamlit dashboard."""

import plotly.express as px
import streamlit as st

from pages_ui import (
    f1_charge,
    f2_technologie,
    f3_pannes,
    f4_priorites,
    journal,
    vue_ensemble,
)
from decision_engine import Engine
from simulate import baseline_state


PAGES = {
    "Vue d'ensemble": vue_ensemble.render,
    "F1 Charge": f1_charge.render,
    "F2 Technologie": f2_technologie.render,
    "F3 Pannes": f3_pannes.render,
    "F4 Priorités": f4_priorites.render,
    "Journal": journal.render,
}

st.set_page_config(page_title="Réseau sans fil adaptatif", layout="wide")

if "state" not in st.session_state:
    st.session_state["state"] = baseline_state()
if "engine" not in st.session_state:
    st.session_state["engine"] = Engine()

st.sidebar.title("Navigation")
if st.sidebar.button("Réinitialiser"):
    st.session_state["state"] = baseline_state()
    st.session_state["engine"] = Engine()

page_name = st.sidebar.radio("Page", list(PAGES))
PAGES[page_name](st.session_state["state"])
