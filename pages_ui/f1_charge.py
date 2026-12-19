"""Page de suivi de la charge réseau."""

import plotly.graph_objects as go
import streamlit as st

from simulate import apply_s1, baseline_state


def _figure(result, thresholds):
    loads_before = result["charges_avant"]
    loads_after = result["charges_apres"]
    ap_ids = list(loads_before)
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=ap_ids,
            y=[loads_before[ap_id] for ap_id in ap_ids],
            name="Avant",
            marker_color="#4c78a8",
            text=[f"{loads_before[ap_id]:.0%}" for ap_id in ap_ids],
            textposition="outside",
        )
    )
    figure.add_trace(
        go.Bar(
            x=ap_ids,
            y=[loads_after[ap_id] for ap_id in ap_ids],
            name="Après propositions",
            marker_color="#2ca02c",
            text=[f"{loads_after[ap_id]:.0%}" for ap_id in ap_ids],
            textposition="outside",
        )
    )
    figure.add_hline(
        y=thresholds["congestion"],
        line_dash="dash",
        line_color="#c62828",
        annotation_text=f"Congestion {thresholds['congestion']:.0%}",
        annotation_position="top left",
    )
    figure.add_hline(
        y=thresholds["target_after_transfer"],
        line_dash="dot",
        line_color="#c95f00",
        annotation_text=f"Cible après transfert {thresholds['target_after_transfer']:.0%}",
        annotation_position="bottom left",
    )
    figure.update_layout(
        title="Charge des points d'accès avant et après",
        barmode="group",
        yaxis=dict(
            title="Charge",
            range=[0, 1.1],
            tickformat=".0%",
            gridcolor="rgba(128,128,128,0.2)",
        ),
        xaxis=dict(title="Point d'accès", type="category"),
        height=420,
        margin=dict(l=20, r=20, t=55, b=30),
    )
    return figure


def render(state):
    st.title("F1 — Optimisation de la charge")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    # A widget key cannot be changed after the widget is created in the same
    # run, so a request made by the "Accepter" button is applied here, before
    # the selector exists.
    if "f1_next_scenario" in st.session_state:
        st.session_state["f1_scenario"] = st.session_state.pop("f1_next_scenario")

    scenario = st.selectbox(
        "État à analyser",
        ["État courant", "S1"],
        key="f1_scenario",
    )
    analysis_state = (
        apply_s1(baseline_state(seed=42)) if scenario == "S1" else state
    )
    load_signature = tuple(
        (ap_id, float(metrics["load"]))
        for ap_id, metrics in analysis_state["aps"].items()
    )
    analysis_key = (
        id(engine),
        scenario,
        load_signature,
        tuple(sorted(analysis_state.get("client_to_ap", {}).items())),
    )
    current_result = (
        engine.findings["F1"]["result"]
        if engine.findings is not None
        else None
    )
    if (
        st.session_state.get("f1_analysis_key") != analysis_key
        or current_result is None
        or current_result.get("charges_avant") != dict(load_signature)
    ):
        engine.run_cycle(analysis_state)
        st.session_state["f1_analysis_key"] = analysis_key

    result = engine.findings["F1"]["result"]
    metrics_before = result["metriques_avant"]
    metrics_after = result["metriques_apres"]
    proposals = result["propositions"]

    st.plotly_chart(
        _figure(result, engine.params["f1"]["load_thresholds"]),
        use_container_width=True,
    )
    metric_columns = st.columns(4)
    metric_columns[0].metric(
        "Charge maximale",
        f"{metrics_after['max_load']:.1%}",
        delta=f"{metrics_after['max_load'] - metrics_before['max_load']:+.1%}",
        delta_color="inverse",
    )
    metric_columns[1].metric(
        "Écart-type des charges",
        f"{metrics_after['standard_deviation']:.3f}",
        delta=(
            f"{metrics_after['standard_deviation'] - metrics_before['standard_deviation']:+.3f}"
        ),
        delta_color="inverse",
    )
    metric_columns[2].metric(
        "Indice de Jain",
        f"{metrics_after['jain_index']:.3f}",
        delta=f"{metrics_after['jain_index'] - metrics_before['jain_index']:+.3f}",
    )
    metric_columns[3].metric(
        "Déplacements proposés",
        str(len(proposals)),
    )

    st.subheader("Propositions de réaffectation")
    if proposals:
        rows = []
        for proposal in proposals:
            gain = (
                proposal["load_avant"]["ap_actuel"]
                - proposal["load_apres"]["ap_actuel"]
            )
            rows.append(
                {
                    "Client": proposal["client"],
                    "AP actuel → AP proposé": (
                        f"{proposal['ap_actuel']} → {proposal['ap_propose']}"
                    ),
                    "Gain sur l'AP source (points)": f"{gain * 100:.1f}",
                }
            )
        st.dataframe(rows, hide_index=True, use_container_width=True)

        recommendations = [
            item
            for item in engine.recommendations
            if item.function == "F1" and item.action is not None
        ]
        for index, proposal in enumerate(proposals):
            st.markdown(f"**{proposal['client']}** — {proposal['justification']}")
            recommendation = next(
                (
                    item
                    for item in recommendations
                    if item.action.get("proposal") == proposal
                ),
                None,
            )
            if recommendation is None:
                continue
            if recommendation.status != "pending":
                decision_labels = {
                    "accepted": "acceptée",
                    "rejected": "rejetée",
                }
                st.caption(
                    f"Décision : {decision_labels[recommendation.status]}."
                )
                continue
            accept, reject = st.columns(2)
            if accept.button("Accepter", key=f"f1_accept_{index}"):
                outcome = engine.valider(
                    recommendation.id,
                    "accepted",
                    "Technicien",
                )
                if outcome["applied"]:
                    st.session_state["state"] = outcome["state_after"]
                    st.session_state["f1_next_scenario"] = "État courant"
                st.rerun()
            if reject.button("Rejeter", key=f"f1_reject_{index}"):
                engine.valider(
                    recommendation.id,
                    "rejected",
                    "Technicien",
                )
                st.rerun()
    else:
        st.info("Aucune réaffectation n'est proposée pour cet état.")

    if result.get("escalate_to_F4", False):
        st.warning(
            f"{result['alerte_technicien']} Escalade vers F4 : "
            "plafonner le trafic P3."
        )
