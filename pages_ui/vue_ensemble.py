"""Vue d'ensemble du réseau et de sa charge initiale."""

import plotly.express as px
import streamlit as st


def render(state):
    st.title("Vue d'ensemble")
    st.write("Suivre l'état initial des points d'accès et du réseau.")
    st.subheader("Charge initiale des points d'accès")

    aps = state["aps"]
    figure = px.bar(
        x=list(aps),
        y=[ap["load"] for ap in aps.values()],
        labels={"x": "Point d'accès", "y": "Charge"},
        title="Charge par point d'accès",
    )
    figure.update_yaxes(tickformat=".0%")
    st.plotly_chart(figure, use_container_width=True)
    st.info("Espace réservé pour les fonctionnalités à venir.")
