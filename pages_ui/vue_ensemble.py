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
        "normal": "#168a57",
        "attention": "#c95f00",
        "congestion": "#c62828",
    }
    figure = go.Figure()
    status_labels = {
        "normal": "Normal",
        "attention": "Attention",
        "congestion": "Congestion",
    }
    figure.add_trace(
        go.Bar(
            x=loads,
            y=ap_ids,
            orientation="h",
            marker_color=[colors[statuses[ap_id]] for ap_id in ap_ids],
            text=[
                f"{load:.1%} · {status_labels[statuses[ap_id]]}"
                for ap_id, load in zip(ap_ids, loads)
            ],
            textposition="outside",
            textfont=dict(size=12, color="#f7f9fc"),
            cliponaxis=False,
            hovertemplate=(
                "%{y}<br>Charge : %{x:.1%}"
                "<br><extra></extra>"
            ),
            showlegend=False,
        )
    )
    figure.add_vrect(
        x0=thresholds["attention"],
        x1=thresholds["congestion"],
        fillcolor="#c95f00",
        opacity=0.08,
        line_width=0,
    )
    figure.add_vrect(
        x0=thresholds["congestion"],
        x1=1,
        fillcolor="#c62828",
        opacity=0.10,
        line_width=0,
    )
    for threshold, label, color in (
        (
            thresholds["attention"],
            "Attention : 60 %",
            "#e09a55",
        ),
        (
            thresholds["congestion"],
            "Congestion : 80 %",
            "#f27c7c",
        ),
    ):
        figure.add_vline(
            x=threshold,
            line_dash="dash",
            line_width=2,
            line_color=color,
        )
    figure.add_annotation(
        x=thresholds["attention"],
        y=1.18,
        xref="x",
        yref="paper",
        text="Attention : 60 %",
        showarrow=False,
        bgcolor="rgba(201,95,0,0.35)",
        bordercolor="#e09a55",
        borderwidth=1,
        borderpad=4,
        font=dict(size=11, color="#f7f9fc"),
    )
    figure.add_annotation(
        x=thresholds["congestion"],
        y=1.32,
        xref="x",
        yref="paper",
        text="Congestion : 80 %",
        showarrow=False,
        bgcolor="rgba(198,40,40,0.35)",
        bordercolor="#f27c7c",
        borderwidth=1,
        borderpad=4,
        font=dict(size=11, color="#f7f9fc"),
    )
    figure.update_layout(
        title="Charge des points d'accès",
        xaxis=dict(
            range=[0, 1.35],
            tickformat=".0%",
            tickvals=[0, 0.2, 0.4, 0.6, 0.8, 1],
            gridcolor="rgba(200,210,225,0.18)",
            zeroline=False,
        ),
        yaxis=dict(
            type="category",
            categoryorder="array",
            categoryarray=ap_ids,
            autorange="reversed",
        ),
        bargap=0.45,
        height=360,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#f7f9fc", size=13),
        showlegend=False,
        margin=dict(l=20, r=20, t=90, b=30),
    )
    return figure


def _plant_figure(state):
    params = load_params()
    catalogue = load_catalogue()
    figure = go.Figure()
    type_colors = {
        "capteur": "#45b649",
        "machine": "#a9b0ba",
        "agv": "#ff8a38",
        "camera": "#ef5350",
        "terminal": "#42a5f5",
        "server": "#ab7df2",
        "iot_gateway": "#26c6da",
        "serveur": "#ab7df2",
        "passerelle": "#26c6da",
    }
    type_names = {
        "capteur": "Capteur IoT",
        "machine": "Machine",
        "agv": "AGV",
        "camera": "Caméra",
        "terminal": "Terminal",
        "server": "Serveur",
        "iot_gateway": "Passerelle IoT",
        "serveur": "Serveur",
        "passerelle": "Passerelle IoT",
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
                    size=10,
                ),
            )
        )

    ap_positions = params["factory"]["access_points"]["position_m"]
    ap_radii = params["factory"]["access_points"]["radius_m"]
    for ap_id, (x, y) in ap_positions.items():
        status = state["access_point_status"].get(ap_id, "up")
        is_down = str(status).lower() in {"down", "failed", "suspect"}
        radius = ap_radii[ap_id]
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
                textfont=dict(size=12, color="#f7f9fc"),
                marker=dict(
                    color=color,
                    size=18,
                    symbol="square",
                ),
                hovertemplate=(
                    f"{ap_id}<br>"
                    f"{'Hors service' if is_down else 'Actif'}"
                    "<br>Rayon : "
                    f"{radius} m"
                    "<extra></extra>"
                ),
            )
        )
        theta = [step * 360 / 100 for step in range(101)]
        figure.add_trace(
            go.Scatter(
                x=[x + radius * math.cos(math.radians(angle)) for angle in theta],
                y=[y + radius * math.sin(math.radians(angle)) for angle in theta],
                mode="lines",
                name=f"{ap_id} : {radius} m",
                line=dict(color=color, width=2.5, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
            )
        )

    figure.update_layout(
        title="Plan de l'usine",
        xaxis=dict(
            title="Position X (m)",
            range=[-2, 122],
            dtick=20,
            gridcolor="rgba(200,210,225,0.16)",
            zeroline=False,
        ),
        yaxis=dict(
            title="Position Y (m)",
            range=[-2, 82],
            dtick=10,
            gridcolor="rgba(200,210,225,0.16)",
            zeroline=False,
            scaleanchor="x",
        ),
        height=650,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color="#f7f9fc", size=13),
        legend=dict(
            orientation="h",
            y=-0.16,
            x=0,
        ),
        margin=dict(l=20, r=20, t=60, b=90),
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
    status_labels = {
        "normal": "Normal",
        "attention": "Attention",
        "congestion": "Congestion",
    }

    charge_column, map_column = st.columns([1, 2])
    with charge_column:
        for ap_id, metrics in state["aps"].items():
            load = metrics["load"]
            status = statuses[ap_id]
            st.progress(
                min(max(float(load), 0.0), 1.0),
                text=f"{ap_id} · {load:.0%} · {status_labels[status]}",
            )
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
