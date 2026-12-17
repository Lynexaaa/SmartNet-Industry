"""Page de synthèse du réseau et des recommandations."""

import math
import plotly.graph_objects as go
import streamlit as st

from loaders import load_catalogue, load_params
from simulate import (
    apply_s1,
    apply_s2,
    apply_s3,
    apply_s4,
    apply_s5,
    baseline_state,
)


SCENARIOS = {
    "Baseline": lambda seed: baseline_state(seed=seed),
    "S1": lambda seed: apply_s1(baseline_state(seed=seed)),
    "S2": lambda seed: apply_s2(baseline_state(seed=seed)),
    "S3": lambda seed: apply_s3(baseline_state(seed=seed)),
    "S4": lambda seed: apply_s4(baseline_state(seed=seed)),
    "S5": lambda seed: apply_s5(baseline_state(seed=seed)),
}


def _ensure_cycle(engine, state):
    if engine.findings is None:
        engine.run_cycle(state)


def _ap_statuses(engine, state):
    if engine.findings is not None:
        return engine.findings["F1"]["statuses"]
    params = load_params()
    thresholds = params["f1"]["load_thresholds"]
    statuses = {}
    for ap_id, metrics in state["aps"].items():
        load = metrics["load"]
        if load >= thresholds["congestion"]:
            statuses[ap_id] = "congestion"
        elif load >= thresholds["attention"]:
            statuses[ap_id] = "attention"
        else:
            statuses[ap_id] = "normal"
    return statuses


def _charge_figure(state, statuses):
    params = load_params()
    thresholds = params["f1"]["load_thresholds"]
    ap_ids = list(state["aps"])
    loads = [state["aps"][ap_id]["load"] for ap_id in ap_ids]
    colors = {
        "normal": "#2ca02c",
        "attention": "#ff7f0e",
        "congestion": "#d62728",
    }
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=loads,
            y=ap_ids,
            orientation="h",
            marker_color=[colors[statuses[ap_id]] for ap_id in ap_ids],
            text=[f"{load:.1%}" for load in loads],
            textposition="outside",
            hovertemplate="%{y}: %{x:.1%}<extra></extra>",
        )
    )
    figure.add_vline(
        x=thresholds["attention"],
        line_dash="dash",
        line_color="#ff7f0e",
        annotation_text="Attention 60 %",
    )
    figure.add_vline(
        x=thresholds["congestion"],
        line_dash="dash",
        line_color="#d62728",
        annotation_text="Congestion 80 %",
    )
    figure.update_layout(
        title="Charge des points d'accès",
        xaxis=dict(range=[0, 1], tickformat=".0%"),
        yaxis=dict(autorange="reversed"),
        bargap=0.45,
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return figure


def _plant_figure(state):
    params = load_params()
    catalogue = load_catalogue()
    figure = go.Figure()
    type_colors = {
        "capteur": "#2ca02c",
        "machine": "#7f7f7f",
        "agv": "#ff7f0e",
        "camera": "#d62728",
        "terminal": "#1f77b4",
        "server": "#9467bd",
        "iot_gateway": "#17becf",
    }
    type_names = {
        "capteur": "Capteur IoT",
        "machine": "Machine",
        "agv": "AGV",
        "camera": "Caméra",
        "terminal": "Terminal",
        "server": "Serveur",
        "iot_gateway": "Passerelle IoT",
    }
    for equipment_type in catalogue["type"].drop_duplicates():
        rows = catalogue[catalogue["type"] == equipment_type]
        figure.add_trace(
            go.Scatter(
                x=rows["x_m"],
                y=rows["y_m"],
                mode="markers",
                name=type_names.get(equipment_type, equipment_type),
                text=rows["id"],
                hovertemplate="%{text}<br>(%{x} m, %{y} m)<extra></extra>",
                marker=dict(
                    color=type_colors.get(equipment_type, "#000000"),
                    size=9,
                ),
            )
        )

    ap_positions = params["factory"]["access_points"]["position_m"]
    ap_radii = params["factory"]["access_points"]["radius_m"]
    for ap_id, (x, y) in ap_positions.items():
        status = state["access_point_status"].get(ap_id, "up")
        is_down = str(status).lower() in {"down", "failed", "suspect"}
        color = "#808080" if is_down else {
            "AP-PROD": "#1f77b4",
            "AP-STOCK": "#ff7f0e",
            "AP-SUP": "#2ca02c",
        }[ap_id]
        figure.add_trace(
            go.Scatter(
                x=[x],
                y=[y],
                mode="markers+text",
                name=ap_id,
                text=[ap_id],
                textposition="bottom center",
                marker=dict(color=color, size=16, symbol="square"),
            )
        )
        radius = ap_radii[ap_id]
        theta = [step * 360 / 100 for step in range(101)]
        figure.add_trace(
            go.Scatter(
                x=[x + radius * math.cos(math.radians(angle)) for angle in theta],
                y=[y + radius * math.sin(math.radians(angle)) for angle in theta],
                mode="lines",
                name=f"{ap_id} : {radius} m",
                line=dict(color=color, width=2, dash="dot"),
                hoverinfo="skip",
            )
        )

    figure.update_layout(
        title="Plan de l'usine",
        xaxis=dict(title="Position X (m)", range=[0, 120]),
        yaxis=dict(title="Position Y (m)", range=[0, 80], scaleanchor="x"),
        height=650,
        legend=dict(orientation="h"),
        margin=dict(l=20, r=20, t=50, b=20),
    )
    figure.add_shape(
        type="rect",
        x0=0,
        y0=0,
        x1=120,
        y1=80,
        line=dict(color="#263238", width=3),
    )
    for x in (60, 100):
        figure.add_vline(x=x, line_color="#9e9e9e", line_width=1)
    return figure


def render(state):
    st.title("Vue d'ensemble")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    mode = st.radio(
        "Mode",
        ["Recommandation", "Simulation"],
        horizontal=True,
        key="engine_mode",
    )
    engine.mode = mode.lower()

    scenario = st.selectbox(
        "Scénario",
        list(SCENARIOS),
        key="overview_scenario",
    )
    scenario_key = f"applied_{scenario}"
    if st.session_state.get("overview_applied_scenario") != scenario:
        seed = 42
        state = SCENARIOS[scenario](seed)
        st.session_state["state"] = state
        st.session_state["overview_applied_scenario"] = scenario
        st.session_state["overview_applied"] = True
        engine.run_cycle(state)
        st.rerun()

    _ensure_cycle(engine, st.session_state["state"])
    state = st.session_state["state"]
    statuses = _ap_statuses(engine, state)

    charge_column, map_column = st.columns([1, 2])
    with charge_column:
        st.plotly_chart(
            _charge_figure(state, statuses),
            use_container_width=True,
        )
    with map_column:
        st.plotly_chart(_plant_figure(state), use_container_width=True)

    st.subheader("Recommandations actives")
    active = [
        recommendation
        for recommendation in engine.recommendations
        if recommendation.status == "pending"
    ]
    if not active:
        st.info("Aucune recommandation active.")
        return
    for recommendation in active:
        with st.container(border=True):
            st.markdown(
                f"**{recommendation.function}** — "
                f"{recommendation.severity} — {recommendation.id}"
            )
            st.write(recommendation.justification)
            accept, reject = st.columns(2)
            if accept.button(
                "Accepter",
                key=f"accept_{recommendation.id}",
            ):
                outcome = engine.valider(
                    recommendation.id,
                    "accepted",
                    "Technicien",
                )
                if mode == "Simulation" and outcome["applied"]:
                    st.session_state["state"] = outcome["state_after"]
                st.rerun()
            if reject.button(
                "Rejeter",
                key=f"reject_{recommendation.id}",
            ):
                engine.valider(
                    recommendation.id,
                    "rejected",
                    "Technicien",
                )
                st.rerun()
