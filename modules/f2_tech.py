"""F2 radio technology recommendations."""

from collections.abc import Mapping
import json
import math
from pathlib import Path
from typing import Any

from loaders import load_params


TECHS_PATH = Path(__file__).resolve().parents[1] / "data" / "techs.json"
CRITERIA = ("portee", "debit", "energie", "mobilite", "latence", "frequence", "fiabilite")


def _rating(ratio, minimum, maximum):
    ratio = min(1.0, max(0.0, ratio))
    return int(minimum + math.ceil(ratio * (maximum - minimum)))


def _numeric_bounds(params, key):
    ranges = []
    for profile in params["catalogue"]["profiles"].values():
        bounds = profile.get(key)
        if bounds is not None:
            ranges.append(bounds)
    if not ranges:
        raise ValueError(f"No configured ranges for {key}")
    return min(bounds[0] for bounds in ranges), max(bounds[1] for bounds in ranges)


def _needs(profile, params):
    """Return the profile's needs on the configured 1-5 scale."""
    scale = params["f2"]["rating_scale"]
    minimum = scale["minimum"]
    maximum = scale["maximum"]
    rules = params["f2"]["importance_rules"]
    span = params["factory"]["dimensions_m"]["length"]
    portee = profile["portee_m"]
    portee_ratio = 0.0 if portee is None else portee / span

    debit_min, debit_max = _numeric_bounds(params, "debit_kbps")
    debit = profile["debit_kbps"]
    if debit is None:
        debit_need = minimum
    elif debit <= 0:
        raise ValueError("debit_kbps must be positive")
    elif debit_max == debit_min:
        debit_need = maximum
    else:
        debit = min(debit_max, max(debit_min, debit))
        debit_ratio = (
            math.log10(debit) - math.log10(debit_min)
        ) / (
            math.log10(debit_max) - math.log10(debit_min)
        )
        debit_need = _rating(debit_ratio, minimum, maximum)

    latency_min, latency_max = _numeric_bounds(params, "latence_ms")
    latency = profile["latence_ms"]
    if latency is None:
        latency_need = minimum
    elif latency <= 0:
        raise ValueError("latence_ms must be positive")
    elif latency_max == latency_min:
        latency_need = maximum
    else:
        latency = min(latency_max, max(latency_min, latency))
        latency_ratio = (
            latency_max - latency
        ) / (
            latency_max - latency_min
        )
        latency_need = _rating(latency_ratio, minimum, maximum)

    frequency_min, frequency_max = _numeric_bounds(params, "frequence_s")
    frequency_max = max(frequency_max, params["scenarios"]["S2"]["interval_s"])
    frequency = profile["frequence_s"]
    if frequency is None:
        frequency_need = minimum
    elif frequency <= 0:
        raise ValueError("frequence_s must be positive")
    elif frequency_max == frequency_min:
        frequency_need = minimum
    else:
        frequency = min(frequency_max, max(frequency_min, frequency))
        frequency_ratio = (
            frequency_max - frequency
        ) / (
            frequency_max - frequency_min
        )
        frequency_need = _rating(frequency_ratio, minimum, maximum)

    mobility_needs = params["f2"]["mobility_need_scale"]
    if not isinstance(profile["mobilite"], str) or profile["mobilite"] not in mobility_needs:
        raise ValueError("mobilite must be fixe, mobile, or tres_mobile")
    energy_need = rules["battery_energy"] if profile["alimentation"] == "pile" else minimum
    reliability_need = (
        rules["high_criticality"]["reliability"]
        if profile["criticite"] >= params["f2"]["criticality_warning_threshold"]
        else rules["default_reliability"]
    )
    return {
        "portee": _rating(portee_ratio, minimum, maximum),
        "debit": debit_need,
        "energie": energy_need,
        "mobilite": mobility_needs[profile["mobilite"]],
        "latence": latency_need,
        "frequence": frequency_need,
        "fiabilite": reliability_need,
    }


def _importances(profile, needs, params):
    scale = params["f2"]["rating_scale"]
    minimum = scale["minimum"]
    rules = params["f2"]["importance_rules"]
    weights = dict(needs)
    weights["energie"] = (
        rules["battery_energy"] if profile["alimentation"] == "pile" else minimum
    )
    weights["mobilite"] = rules["mobility"][profile["mobilite"]]
    if profile["criticite"] >= params["f2"]["criticality_warning_threshold"]:
        weights["latence"] = rules["high_criticality"]["latency"]
        weights["fiabilite"] = rules["high_criticality"]["reliability"]
    else:
        latency = profile["latence_ms"]
        weights["latence"] = (
            rules["relaxed_latency"]
            if latency is not None and latency > rules["relaxed_latency_ms"]
            else needs["latence"]
        )
        weights["fiabilite"] = rules["default_reliability"]
    if (
        profile["frequence_s"] is not None
        and profile["frequence_s"] >= rules["rare_interval_s"]
    ):
        weights["frequence"] = rules["rare_frequency"]
    return weights


def _validate_profile(profile):
    required = {
        "portee_m",
        "debit_kbps",
        "latence_ms",
        "frequence_s",
        "mobilite",
        "alimentation",
        "criticite",
        "besoin_externe",
    }
    missing = required.difference(profile)
    if missing:
        raise ValueError(f"Missing profile fields: {', '.join(sorted(missing))}")
    if not isinstance(profile["alimentation"], str) or profile["alimentation"] not in {
        "secteur",
        "pile",
    }:
        raise ValueError("alimentation must be secteur or pile")
    if type(profile["criticite"]) is not int or not 1 <= profile["criticite"] <= 5:
        raise ValueError("criticite must be an integer from 1 to 5")
    if type(profile["besoin_externe"]) is not bool:
        raise ValueError("besoin_externe must be a boolean")
    for key in ("portee_m", "debit_kbps", "latence_ms", "frequence_s"):
        value = profile[key]
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float))
        ):
            raise ValueError(f"{key} must be a number or None")
        if value is not None and not math.isfinite(value):
            raise ValueError(f"{key} must be finite")
        if value is not None and value <= 0:
            raise ValueError(f"{key} must be positive")


def recommander(
    profile: dict[str, Any],
    method: str = "D7",
    importance_overrides: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Return a radio ranking for a profile without changing equipment settings."""
    if not isinstance(profile, dict):
        raise TypeError("profile must be a dictionary")
    _validate_profile(profile)
    if not isinstance(method, str) or method not in {"D7", "sat"}:
        raise ValueError("method must be D7 or sat")
    params = load_params()
    if importance_overrides is not None:
        if not isinstance(importance_overrides, Mapping):
            raise TypeError("importance_overrides must be a mapping")
        unknown = set(importance_overrides).difference(CRITERIA)
        if unknown:
            raise ValueError(
                f"Unknown importance criteria: {', '.join(sorted(unknown))}"
            )
        scale = params["f2"]["rating_scale"]
        for criterion, value in importance_overrides.items():
            if type(value) is not int or not (
                scale["minimum"] <= value <= scale["maximum"]
            ):
                raise ValueError(
                    f"Importance for {criterion} must be an integer from "
                    f"{scale['minimum']} to {scale['maximum']}"
                )

    with TECHS_PATH.open(encoding="utf-8") as techs_file:
        technologies = json.load(techs_file)

    needs = _needs(profile, params)
    weights = _importances(profile, needs, params)
    if importance_overrides:
        weights.update(importance_overrides)
    minimum_satisfaction = params["f2"]["elimination"]["minimum_need_satisfaction"]
    criterion_map = {
        "range": "portee",
        "throughput": "debit",
        "latency": "latence",
        "mobility": "mobilite",
        "cadence": "frequence",
    }
    criteria = params["f2"]["elimination"]["criteria"]
    unknown = set(criteria).difference(criterion_map)
    if unknown:
        raise ValueError(
            f"Unsupported elimination criteria: {', '.join(sorted(unknown))}"
        )

    ranking = []
    eliminated = []
    mesh_alternative = None
    for name, technology in technologies.items():
        if name == "4G/5G" and not profile["besoin_externe"]:
            eliminated.append(
                {
                    "technologie": name,
                    "raison": (
                        "Besoin externe absent ; 4G/5G nécessite un réseau "
                        "opérateur ou privé."
                    ),
                }
            )
            continue

        failures = []
        for configured_criterion in criteria:
            criterion = criterion_map[configured_criterion]
            if criterion == "portee":
                max_range = params["f2"]["range_max_m"][name]
                if (
                    profile["portee_m"] is not None
                    and profile["portee_m"] > max_range
                ):
                    failures.append(
                        ("portee", f"{profile['portee_m']:g} m > {max_range:g} m")
                    )
                continue
            need = needs[criterion]
            note = technology[criterion]["note"]
            satisfaction = min(note / need, 1.0)
            if satisfaction < minimum_satisfaction:
                failures.append((criterion, satisfaction))
        if failures:
            labels = {
                "debit": "débit",
                "latence": "latence",
                "mobilite": "mobilité",
                "frequence": "cadence",
            }
            details = []
            for criterion, value in failures:
                if criterion == "portee":
                    details.append(f"portée maximale dépassée ({value})")
                else:
                    details.append(
                        f"{labels[criterion]} sous le seuil "
                        f"({value:.2f} < {minimum_satisfaction:g})"
                    )
            eliminated.append(
                {
                    "technologie": name,
                    "raison": (
                        f"{name} est éliminée : {'; '.join(details)}."
                    ),
                }
            )
            failed_criteria = [criterion for criterion, _ in failures]
            if name == "Zigbee" and failed_criteria == ["portee"]:
                mesh_alternative = "Zigbee avec routeurs relais"
            continue

        contributions = {}
        numerator = 0.0
        for criterion in CRITERIA:
            note = technology[criterion]["note"]
            importance = weights[criterion]
            satisfaction = min(note / needs[criterion], 1.0)
            value = note if method == "D7" else satisfaction
            numerator += importance * value
            contributions[criterion] = {
                "importance": importance,
                "note": note,
                "satisfaction": satisfaction,
            }
        denominator = (
            5 * sum(weights.values())
            if method == "D7"
            else sum(weights.values())
        )
        for contribution in contributions.values():
            value = (
                contribution["note"]
                if method == "D7"
                else contribution["satisfaction"]
            )
            contribution["contribution"] = (
                contribution["importance"] * value / denominator
            )
        ranking.append(
            {
                "technologie": name,
                "score": numerator / denominator,
                "contributions": contributions,
            }
        )

    ranking.sort(key=lambda result: result["score"], reverse=True)
    warning_threshold = params["f2"]["criticality_warning_threshold"]
    warnings = []
    if profile["criticite"] >= warning_threshold:
        warnings.append("Prévoir une seconde voie de transmission pour cet équipement.")

    wired_first = (
        profile["mobilite"] == "fixe" and profile["alimentation"] == "secteur"
    )
    alternative = mesh_alternative
    if alternative is None and wired_first and ranking:
        alternative = f"Repli radio : {ranking[0]['technologie']}"
    radio_fallback = ranking[0]["technologie"] if wired_first and ranking else None

    return {
        "classement": ranking,
        "elimines": eliminated,
        "avertissements": warnings,
        "alternative": alternative,
        "filaire_recommande": wired_first,
        "radio_fallback": radio_fallback,
        "equipement": profile.get("equipement"),
    }


def explain(result: Mapping[str, Any]) -> str:
    """Return a French sentence explaining an F2 result."""
    eliminated = result["elimines"]
    if eliminated:
        throughput_rejection = next(
            (
                item
                for item in eliminated
                if "débit sous le seuil" in item["raison"]
                and item["technologie"] == "LoRaWAN"
            ),
            None,
        )
        item = throughput_rejection or next(
            (
                rejected
                for rejected in eliminated
                if "débit sous le seuil" in rejected["raison"]
            ),
            eliminated[0],
        )
        reason = item["raison"].split(" : ", 1)[-1].rstrip(".")
        if "débit sous le seuil" in reason:
            reason = "débit insuffisant"
        elif "latence sous le seuil" in reason:
            reason = "latence insuffisante"
        elif "portée maximale dépassée" in reason:
            reason = "portée maximale dépassée"
        elif reason.startswith("Besoin externe absent"):
            reason = "besoin externe absent"
        equipment = result.get("equipement")
        context = f" pour {equipment}" if equipment else ""
        return f"{item['technologie']} écartée{context} : {reason}."
    if result["classement"]:
        technology = result["classement"][0]["technologie"]
        return f"{technology} retenue : meilleur score du profil."
    return "Aucune technologie retenue : aucun candidat ne satisfait le profil."
