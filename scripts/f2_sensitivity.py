"""Measure F2 top-choice changes after importance adjustments."""

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from loaders import load_params
from modules.f2_tech import CRITERIA, TECHS_PATH, recommander


CSV_PATH = ROOT / "results" / "f2_sensitivity.csv"
SUMMARY_CSV_PATH = ROOT / "results" / "f2_sensitivity_summary.csv"
CSV_FIELDS = (
    "profile",
    "equipment",
    "criterion",
    "change",
    "importance_before",
    "importance_after",
    "top_before",
    "top_after",
    "score_before",
    "score_after",
    "justification",
)
SUMMARY_FIELDS = (
    "profil",
    "techs_eligibles",
    "premier",
    "deuxieme",
    "marge",
    "cas_testes",
    "bascules",
)


def _rank(technologies, eligible, weights):
    denominator = 5 * sum(weights.values())
    ranking = []
    for name, technology in technologies.items():
        if name not in eligible:
            continue
        numerator = sum(
            weights[criterion] * technology[criterion]["note"]
            for criterion in CRITERIA
        )
        ranking.append(
            {
                "technologie": name,
                "score": numerator / denominator,
            }
        )
    ranking.sort(key=lambda item: item["score"], reverse=True)
    return ranking


def _profile_rows(profile_name, profile, technologies):
    result = recommander(profile)
    if not result["classement"]:
        raise ValueError(f"No eligible technologies for profile {profile_name}")

    eligible = {item["technologie"] for item in result["classement"]}
    weights = {
        criterion: detail["importance"]
        for criterion, detail in result["classement"][0]["contributions"].items()
    }
    baseline = _rank(technologies, eligible, weights)
    base_top = result["classement"][0]["technologie"]
    if baseline[0]["technologie"] != base_top:
        raise RuntimeError(f"Sensitivity baseline differs for profile {profile_name}")
    base_scores = {item["technologie"]: item["score"] for item in baseline}
    rows = []

    for criterion in CRITERIA:
        importance = weights[criterion]
        for change in (1, -1):
            adjusted_importance = importance + change
            if not 1 <= adjusted_importance <= 5:
                continue
            adjusted_weights = dict(weights)
            adjusted_weights[criterion] = adjusted_importance
            adjusted = _rank(technologies, eligible, adjusted_weights)
            new_top = adjusted[0]["technologie"]
            if new_top == base_top:
                continue
            new_score = next(
                item["score"] for item in adjusted if item["technologie"] == new_top
            )
            old_score = base_scores[base_top]
            rows.append(
                {
                    "profile": profile_name,
                    "equipment": profile["equipement"],
                    "criterion": criterion,
                    "change": f"{change:+d}",
                    "importance_before": importance,
                    "importance_after": adjusted_importance,
                    "top_before": base_top,
                    "top_after": new_top,
                    "score_before": f"{old_score:.6f}",
                    "score_after": f"{new_score:.6f}",
                    "justification": (
                        f"Le poids de {criterion} passe de {importance} à "
                        f"{adjusted_importance} et fait passer le premier choix "
                        f"de {base_top} à {new_top} ; son score devient "
                        f"{new_score:.3f}, devant {base_top} à {old_score:.3f}."
                    ),
                }
            )
    return rows


def _profile_summary(profile_name, profile, switch_rows):
    result = recommander(profile)
    ranking = result["classement"]
    if not ranking:
        raise ValueError(f"No eligible technologies for profile {profile_name}")

    weights = {
        criterion: ranking[0]["contributions"][criterion]["importance"]
        for criterion in CRITERIA
    }
    cases_tested = sum(
        1
        for criterion in CRITERIA
        for change in (1, -1)
        if 1 <= weights[criterion] + change <= 5
    )
    second = ranking[1] if len(ranking) > 1 else None
    margin = ranking[0]["score"] - second["score"] if second else None
    return {
        "profil": profile_name,
        "techs_eligibles": len(ranking),
        "premier": ranking[0]["technologie"],
        "deuxieme": second["technologie"] if second else "",
        "marge": f"{margin:.6f}" if margin is not None else "",
        "cas_testes": cases_tested,
        "bascules": sum(row["profile"] == profile_name for row in switch_rows),
    }


def generate_sensitivity(params):
    profiles = params["f2"]["reference_profiles"]
    with TECHS_PATH.open(encoding="utf-8") as techs_file:
        technologies = json.load(techs_file)

    rows = []
    summary_rows = []
    for profile_name, profile in profiles.items():
        profile_rows = _profile_rows(profile_name, profile, technologies)
        rows.extend(profile_rows)
        summary_rows.append(
            _profile_summary(profile_name, profile, profile_rows)
        )

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    with SUMMARY_CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        writer.writerows(summary_rows)
    return rows


def main():
    rows = generate_sensitivity(load_params())
    print(f"Top-choice changes: {len(rows)}")
    print(f"CSV: {CSV_PATH}")
    print(f"Summary CSV: {SUMMARY_CSV_PATH}")


if __name__ == "__main__":
    main()
