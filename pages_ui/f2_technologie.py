"""Page de choix des technologies radio."""

import plotly.graph_objects as go
import pandas as pd
import streamlit as st


CRITERIA = {
    "portee": "Portée",
    "debit": "Débit",
    "energie": "Énergie",
    "mobilite": "Mobilité",
    "latence": "Latence",
    "frequence": "Fréquence",
    "fiabilite": "Fiabilité",
}


def _ranking_figure(result):
    ranking = result["classement"]
    technologies = [item["technologie"] for item in ranking]
    figure = go.Figure()
    for index, (criterion, label) in enumerate(CRITERIA.items()):
        contributions = [
            item["contributions"][criterion]["contribution"]
            for item in ranking
        ]
        figure.add_trace(
            go.Bar(
                x=contributions,
                y=technologies,
                orientation="h",
                name=label,
                marker_color=(
                    f"hsl({index * 47}, 60%, 52%)"
                ),
                text=(
                    [f"{item['score']:.2f}" for item in ranking]
                    if index == len(CRITERIA) - 1
                    else None
                ),
                textposition="outside" if index == len(CRITERIA) - 1 else "none",
                hovertemplate=(
                    f"{label} : %{{x:.3f}}<extra></extra>"
                ),
            )
        )
    figure.update_layout(
        title="Classement et contribution de chaque critère",
        barmode="stack",
        xaxis=dict(
            title="Score pondéré",
            range=[0, 1.15],
            tickformat=".0%",
            gridcolor="rgba(128,128,128,0.2)",
        ),
        yaxis=dict(
            title="Technologie",
            type="category",
            categoryorder="array",
            categoryarray=technologies,
            autorange="reversed",
        ),
        height=max(300, 58 * len(technologies)),
        margin=dict(l=20, r=35, t=55, b=30),
        legend=dict(orientation="h", y=-0.2),
    )
    return figure


def _profile_form(engine):
    st.subheader("Profil de l'équipement")
    params = engine.params
    default_profile = {
        "equipement": "Capteur de température sur pile",
        "portee_m": params["scenarios"]["S2"]["distance_m"],
        "debit_kbps": 0.1,
        "latence_ms": 60000,
        "frequence_s": params["scenarios"]["S2"]["interval_s"],
        "mobilite": "fixe",
        "alimentation": "pile",
        "criticite": params["scenarios"]["S2"]["criticality"],
        "besoin_externe": False,
    }

    name = st.text_input("Équipement", value=default_profile["equipement"])
    first, second = st.columns(2)
    with first:
        range_m = st.number_input(
            "Portée requise (m)",
            min_value=0.1,
            value=float(default_profile["portee_m"]),
            step=1.0,
        )
        throughput = st.number_input(
            "Débit requis (kb/s)",
            min_value=0.1,
            value=float(default_profile["debit_kbps"]),
            step=0.1,
        )
        latency = st.number_input(
            "Latence maximale (ms)",
            min_value=0.1,
            value=float(default_profile["latence_ms"]),
            step=1.0,
        )
        interval = st.number_input(
            "Fréquence d'envoi (s)",
            min_value=0.1,
            value=float(default_profile["frequence_s"]),
            step=1.0,
        )
    with second:
        mobility = st.selectbox(
            "Mobilité",
            ["fixe", "mobile", "tres_mobile"],
            index=0,
            format_func={
                "fixe": "Fixe",
                "mobile": "Mobile",
                "tres_mobile": "Très mobile",
            }.get,
        )
        power = st.selectbox(
            "Alimentation",
            ["pile", "secteur"],
            index=0,
            format_func={"pile": "Sur pile", "secteur": "Secteur"}.get,
        )
        criticality = st.slider(
            "Criticité",
            min_value=1,
            max_value=5,
            value=default_profile["criticite"],
        )
        external = st.checkbox(
            "Besoin d'une liaison externe",
            value=default_profile["besoin_externe"],
        )

    return {
        "equipement": name,
        "portee_m": range_m,
        "debit_kbps": throughput,
        "latence_ms": latency,
        "frequence_s": interval,
        "mobilite": mobility,
        "alimentation": power,
        "criticite": criticality,
        "besoin_externe": external,
    }


def render(state):
    st.title("F2 — Choix d'une technologie")
    engine = st.session_state.get("engine")
    if engine is None:
        st.info("Le moteur décisionnel n'est pas initialisé.")
        return

    profile = _profile_form(engine)
    profile_key = (
        id(engine),
        tuple((key, profile[key]) for key in profile),
    )
    if st.session_state.get("f2_profile_key") != profile_key:
        baseline = engine.recommander_technologie(profile)
        st.session_state["f2_profile_key"] = profile_key
        st.session_state["f2_baseline_result"] = baseline

    baseline = st.session_state["f2_baseline_result"]
    baseline_weights = (
        {
            criterion: detail["importance"]
            for criterion, detail in baseline["classement"][0][
                "contributions"
            ].items()
        }
        if baseline["classement"]
        else {criterion: 3 for criterion in CRITERIA}
    )
    st.subheader("Importance des critères")
    slider_columns = st.columns(4)
    importances = {}
    for index, (criterion, label) in enumerate(CRITERIA.items()):
        with slider_columns[index % len(slider_columns)]:
            importances[criterion] = st.slider(
                label,
                min_value=1,
                max_value=5,
                value=baseline_weights[criterion],
                key=f"f2_importance_{criterion}",
            )

    result_key = (
        profile_key,
        tuple(importances.items()),
    )
    if st.session_state.get("f2_result_key") != result_key:
        if importances == baseline_weights:
            result = baseline
        else:
            result = engine.recommander_technologie(
                profile,
                importance_overrides=importances,
            )
        st.session_state["f2_result_key"] = result_key
        st.session_state["f2_result"] = result

    result = st.session_state["f2_result"]
    baseline_choice = (
        baseline["classement"][0]["technologie"]
        if baseline["classement"]
        else "Aucune technologie"
    )
    current_choice = (
        result["classement"][0]["technologie"]
        if result["classement"]
        else "Aucune technologie"
    )
    st.subheader(f"Technologie recommandée : {current_choice}")
    if current_choice == baseline_choice:
        st.info(f"Le premier choix reste {current_choice} avec ces importances.")
    else:
        st.success(
            f"Le premier choix change : {baseline_choice} → {current_choice}."
        )

    if result["classement"]:
        st.plotly_chart(_ranking_figure(result), use_container_width=True)
        rows = []
        for item in result["classement"]:
            row = {
                "Technologie": item["technologie"],
                "Score": f"{item['score']:.3f}",
            }
            row.update(
                {
                    CRITERIA[criterion]: (
                        f"{detail['contribution'] * 100:.1f} %"
                    )
                    for criterion, detail in item["contributions"].items()
                }
            )
            rows.append(row)
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.warning("Aucune technologie ne satisfait le profil saisi.")

    st.subheader("Technologies écartées")
    if result["elimines"]:
        for item in result["elimines"]:
            st.markdown(f"- **{item['technologie']}** : {item['raison']}")
    else:
        st.info("Aucune technologie n'a été écartée.")

    for warning in result["avertissements"]:
        st.warning(warning)
    if result["alternative"]:
        st.info(f"Alternative : {result['alternative']}.")
    st.caption(
        "Cette page est une aide à la décision ; aucune radio n'est "
        "reconfigurée."
    )
