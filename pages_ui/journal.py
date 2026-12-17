"""Journal des décisions du moteur."""

import streamlit as st


def render(state):
    st.title("Journal")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    function = st.selectbox(
        "Fonction",
        ["Toutes", "F1", "F2", "F3", "F4"],
        key="journal_function",
    )
    decision = st.selectbox(
        "Décision",
        ["Toutes", "accepted", "rejected"],
        key="journal_decision",
    )
    filtre = {}
    if function != "Toutes":
        filtre["function"] = function
    if decision != "Toutes":
        filtre["decision"] = decision
    history = engine.historique(filtre)
    if history.empty:
        st.info("Aucune décision enregistrée.")
    else:
        st.dataframe(history, use_container_width=True)

    csv_data = history.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "Exporter le journal en CSV",
        data=csv_data,
        file_name="journal_engine.csv",
        mime="text/csv",
        key="journal_csv",
    )
