"""Page de suivi des pannes et reprises."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from simulate import apply_s3, apply_s4, baseline_state


def _failure_state(element, server_link):
    state = baseline_state(seed=42)
    if element == "AP-STOCK":
        return apply_s3(state)
    if element == server_link:
        return apply_s4(state)
    if element in state["aps"]:
        state["access_point_status"][element] = "down"
        state["aps"][element]["status"] = "down"
    elif element.startswith("GW-IOT-"):
        state.setdefault("gateway_status", {})[element] = "down"
    elif element is not None:
        state["link_states"][element] = "down"
    return state


def _timeline_figure(events):
    colors = {"SUSPECT": "#d98200", "DOWN": "#c62828", "OK": "#168a57"}
    figure = go.Figure(
        go.Scatter(
            x=[event.time for event in events],
            y=[event.state for event in events],
            text=[
                f"{event.state} — {event.time:g} s"
                for event in events
            ],
            mode="lines+markers+text",
            textposition="top center",
            marker=dict(
                color=[colors.get(event.state, "#607d8b") for event in events],
                size=12,
            ),
            line=dict(color="#607d8b", width=2),
            hovertemplate="%{text}<extra></extra>",
        )
    )
    figure.update_layout(
        title="Chronologie des sondes",
        xaxis=dict(title="Temps (s)", rangemode="tozero"),
        yaxis=dict(
            title="État",
            type="category",
            categoryorder="array",
            categoryarray=["SUSPECT", "DOWN", "OK"],
        ),
        height=300,
        showlegend=False,
        margin=dict(l=20, r=20, t=55, b=35),
    )
    return figure


def _impact_table(impact, inventory):
    inventory_by_id = inventory.set_index("id")
    rows = [
        {
            "Équipement": item["id"],
            "Type": inventory_by_id.loc[item["id"], "type"],
            "Zone": item["zone"],
            "Criticité": item["criticite"],
        }
        for item in impact
    ]
    frame = pd.DataFrame(rows)
    colors = {
        1: "#e8f5e9",
        2: "#dcedc8",
        3: "#fff9c4",
        4: "#ffe0b2",
        5: "#ffcdd2",
    }

    def color_criticality(row):
        color = colors.get(int(row["Criticité"]), "#ffffff")
        return [f"background-color: {color}; color: #222222"] * len(row)

    return frame.style.apply(color_criticality, axis=1)


def render(_state):
    st.title("F3 — Détection des pannes et reprise")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    params = engine.params
    core_id = params["network"]["devices"]["core"]["name"]
    server_id = params["network"]["devices"]["servers"]["supervision"]["name"]
    server_link = next(
        link["id"]
        for link in engine.knowledge_base["topology"]["links"]
        if link["source"] == core_id and link["destination"] == server_id
    )
    choices = {
        "Choisir un élément": None,
        "AP-PROD": "AP-PROD",
        "AP-STOCK": "AP-STOCK",
        "AP-SUP": "AP-SUP",
        "Passerelle IoT — GW-IOT-1": "GW-IOT-1",
        "Passerelle IoT — GW-IOT-2": "GW-IOT-2",
        "Lien SW-CORE → SRV-01": server_link,
    }
    selected = st.selectbox(
        "Élément en panne",
        list(choices),
        key="f3_failed_element",
    )
    element = choices[selected]
    if element is None:
        st.info("Sélectionnez un élément pour lancer les sondes et la reprise.")
        return

    analysis_state = _failure_state(element, server_link)
    analysis_key = (id(engine), element)
    selected_failure = (
        next(
            (
                failure
                for failure in engine.findings["F3"]["failures"]
                if failure["element"] == element
            ),
            None,
        )
        if engine.findings is not None
        else None
    )
    if (
        st.session_state.get("f3_analysis_key") != analysis_key
        or selected_failure is None
    ):
        engine.run_cycle(analysis_state)
        st.session_state["f3_analysis_key"] = analysis_key
        selected_failure = next(
            failure
            for failure in engine.findings["F3"]["failures"]
            if failure["element"] == element
        )

    detection = selected_failure
    recovery = detection["recovery"]
    mttd_target = params["f3"]["mttd_target_s"]
    metrics = st.columns(2)
    metrics[0].metric(
        "MTTD mesuré / cible",
        f"{detection['mttd_s']:g} s / {mttd_target:g} s",
    )
    metrics[1].metric(
        "MTTR mesuré",
        f"{recovery['metrics']['mttr_s']:g} s",
    )

    st.plotly_chart(
        _timeline_figure(detection["event_log"]),
        use_container_width=True,
    )
    inventory = engine.knowledge_base["inventory"]
    st.subheader(f"Équipements impactés — {len(detection['impact'])}")
    st.dataframe(
        _impact_table(detection["impact"], inventory),
        hide_index=True,
        use_container_width=True,
    )

    proposals = recovery["propositions"]
    st.subheader("Plan de reprise")
    if proposals:
        recovery_rows = [
            {
                "Équipement": proposal["equipement"],
                "AP proposé": proposal["ap_propose"] or "—",
                "Statut": proposal["statut"],
            }
            for proposal in proposals
        ]
        st.dataframe(
            pd.DataFrame(recovery_rows),
            hide_index=True,
            use_container_width=True,
        )
        unrecoverable = [
            proposal
            for proposal in proposals
            if proposal["ap_propose"] is None
        ]
        for proposal in unrecoverable:
            st.error(
                f"{proposal['equipement']} — "
                "non récupérable, intervention requise"
            )

        if element == server_link:
            st.error("non récupérable sans lien secondaire.")
            st.info(
                "Recommandation de redondance : ajouter un lien secondaire "
                "entre SW-CORE et SRV-01."
            )

        recommendations = {
            item.action["proposal"]["equipement"]: item
            for item in engine.recommendations
            if (
                item.function == "F3"
                and item.action is not None
                and item.action.get("proposal") is not None
            )
        }
        available = [
            proposal["equipement"]
            for proposal in proposals
            if proposal["equipement"] in recommendations
        ]
        if available:
            equipment = st.selectbox(
                "Équipement à valider ou rejeter",
                available,
                key="f3_recovery_equipment",
            )
            recommendation = recommendations[equipment]
            if recommendation.status == "pending":
                accept, reject = st.columns(2)
                if accept.button("Accepter", key="f3_accept"):
                    outcome = engine.valider(
                        recommendation.id,
                        "accepted",
                        "Technicien",
                    )
                    if outcome["applied"]:
                        st.session_state["state"] = outcome["state_after"]
                    st.rerun()
                if reject.button("Rejeter", key="f3_reject"):
                    engine.valider(
                        recommendation.id,
                        "rejected",
                        "Technicien",
                    )
                    st.rerun()
            else:
                decisions = {"accepted": "acceptée", "rejected": "rejetée"}
                st.caption(f"Décision : {decisions[recommendation.status]}.")

    st.metric(
        "Équipements récupérés",
        f"{recovery['metrics']['pourcentage_recupere']:.0f} %",
    )
