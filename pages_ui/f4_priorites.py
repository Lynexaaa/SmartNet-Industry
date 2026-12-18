"""Page de priorisation du trafic."""

import time

from plotly.subplots import make_subplots
import plotly.graph_objects as go
import streamlit as st

from simulate import apply_s5, baseline_state


def _s5_results(engine, capacity_mbps, p0_cap_percent):
    return engine.simuler_priorites(
        capacity_mbps=capacity_mbps,
        p0_cap_percent=p0_cap_percent,
    )


def _results_figure(results):
    classes = ("P0", "P1", "P2", "P3")
    figure = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Taux de livraison", "Délai moyen (ms)"),
    )
    for discipline, label, color in (
        ("fifo", "Sans priorité (FIFO)", "#607d8b"),
        ("priority", "Avec priorité", "#2b6cb0"),
    ):
        metrics = results[discipline]
        figure.add_trace(
            go.Bar(
                x=classes,
                y=[metrics[class_name]["delivery_rate"] for class_name in classes],
                name=label,
                marker_color=color,
                hovertemplate="%{x} : %{y:.1%}<extra></extra>",
            ),
            row=1,
            col=1,
        )
        figure.add_trace(
            go.Bar(
                x=classes,
                y=[metrics[class_name]["mean_delay_ms"] for class_name in classes],
                name=label,
                marker_color=color,
                showlegend=False,
                hovertemplate="%{x} : %{y:.2f} ms<extra></extra>",
            ),
            row=1,
            col=2,
        )
    figure.update_layout(
        title="Scénario S5 — sans et avec priorité",
        barmode="group",
        height=430,
        margin=dict(l=20, r=20, t=75, b=35),
        legend=dict(orientation="h", y=-0.16),
    )
    figure.update_yaxes(
        title_text="Livraison",
        range=[0, 1.05],
        tickformat=".0%",
        row=1,
        col=1,
    )
    figure.update_yaxes(
        title_text="Délai moyen (ms)",
        rangemode="tozero",
        row=1,
        col=2,
    )
    return figure


def _alarm_panel(engine):
    alarm = st.session_state.get("f4_alarm")
    if alarm is None:
        return

    duration = engine.params["f4"]["alarm_camera_promotion"]["duration_s"]
    elapsed = max(0.0, time.monotonic() - alarm["started_at"])
    remaining = max(0.0, duration - elapsed)
    zone = alarm["zone"]
    now_s = alarm["simulation_time_s"] + elapsed
    inventory = engine.knowledge_base["inventory"]
    cameras = inventory[
        inventory["type"].eq("camera") & inventory["zone"].eq(zone)
    ]
    active_alarms = {zone: alarm["simulation_time_s"]}
    promoted = []
    for row in cameras.to_dict(orient="records"):
        result = engine.classer_flux(
            {"type": "camera", "zone": zone},
            alarmes_actives=active_alarms,
            temps_s=now_s,
        )
        promoted.append(
            {
                "Caméra": row["id"],
                "Classe": result["class"],
                "Promotion active": result["class"] == "P1",
            }
        )

    minutes, seconds = divmod(int(remaining), 60)
    st.metric("Temps restant avant le retour en P3", f"{minutes:02d}:{seconds:02d}")
    st.progress(remaining / duration)
    if remaining:
        st.success(f"Alarme active en zone {zone} : caméras promues de P3 à P1.")
    else:
        st.info("La promotion est terminée ; les caméras sont revenues en P3.")
    st.dataframe(
        promoted,
        hide_index=True,
        use_container_width=True,
    )


if hasattr(st, "fragment"):
    _live_alarm_panel = st.fragment(run_every="1s")(_alarm_panel)
else:
    _live_alarm_panel = _alarm_panel


def _ensure_s5_cycle(engine):
    state = apply_s5(baseline_state(seed=42))
    key = (id(engine), "S5")
    has_priority_recommendation = any(
        item.function == "F4" for item in engine.recommendations
    )
    if (
        st.session_state.get("f4_analysis_key") != key
        or not has_priority_recommendation
    ):
        engine.run_cycle(state)
        st.session_state["f4_analysis_key"] = key


def render(_state):
    st.title("F4 — Priorisation du trafic")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    _ensure_s5_cycle(engine)
    rules = engine.params["f4"]["classes"]
    rows = []
    for class_name in ("P0", "P1", "P2", "P3"):
        rule = rules[class_name]
        if class_name == "P0":
            share = f"Priorité stricte, plafond {rule['cap_percent']} %"
        elif class_name in {"P1", "P2"}:
            share = f"{rule['reserved_percent']} % garantis"
        else:
            share = (
                f"Reste (~{rule['normal_share_approx_percent']} %), "
                f"plafond {rule['congestion_cap_approx_percent']} %"
            )
        rows.append(
            {
                "Classe": class_name,
                "DSCP": f"{rule['dscp']['name']} ({rule['dscp']['decimal']})",
                "WMM": rule["wmm"],
                "Part / plafond": share,
            }
        )
    st.subheader("Règles de priorité")
    st.dataframe(rows, hide_index=True, use_container_width=True)

    recommendations = [
        item
        for item in engine.recommendations
        if item.function == "F4"
    ]
    if recommendations:
        recommendation = recommendations[-1]
        if recommendation.status == "pending":
            validate, reject = st.columns(2)
            if validate.button("Valider les règles", key="f4_validate"):
                engine.valider(
                    recommendation.id,
                    "accepted",
                    "Technicien",
                )
                st.rerun()
            if reject.button("Rejeter les règles", key="f4_reject"):
                engine.valider(
                    recommendation.id,
                    "rejected",
                    "Technicien",
                )
                st.rerun()
        else:
            decisions = {"accepted": "validées", "rejected": "rejetées"}
            st.caption(f"Règles {decisions[recommendation.status]}.")

    defaults = engine.params["f4"]
    capacity = st.slider(
        "Capacité du lien montant de l'AP (Mbit/s)",
        min_value=5,
        max_value=60,
        value=int(defaults["ap_uplink_capacity_mbps"]),
        key="f4_capacity",
    )
    p0_cap = st.slider(
        "Plafond de service P0 (%)",
        min_value=1,
        max_value=20,
        value=int(defaults["classes"]["P0"]["cap_percent"]),
        key="f4_p0_cap",
    )
    results = _s5_results(engine, capacity, p0_cap)
    p0_delivery = results["priority"]["P0"]["delivery_rate"]
    st.metric("Livraison P0 avec priorité", f"{p0_delivery:.0%}")
    st.plotly_chart(_results_figure(results), use_container_width=True)

    st.subheader("Promotion temporaire des caméras")
    zones = {
        "Production": "production",
        "Stockage": "stockage",
        "Supervision": "supervision",
    }
    zone_label = st.selectbox(
        "Zone de l'alarme",
        list(zones),
        index=1,
        key="f4_alarm_zone",
    )
    if st.button("Émettre une alarme", key="f4_emit_alarm"):
        st.session_state["f4_alarm"] = {
            "zone": zones[zone_label],
            "started_at": time.monotonic(),
            "simulation_time_s": float(engine.env.now),
        }
    _live_alarm_panel(engine)
