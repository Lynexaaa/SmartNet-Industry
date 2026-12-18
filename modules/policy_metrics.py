"""Shared calculations used by independent decision policies."""

import math
from collections.abc import Mapping
from numbers import Real
from typing import Any


_LOAD_METRICS = {
    "clients": "client_count",
    "throughput": "throughput_mbps",
    "channel_use": "channel_utilisation",
    "retransmissions": "retransmission_rate",
}


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{label} must be a non-negative number")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return result


def score_charge(ap: Mapping[str, Any], config: Mapping[str, Any]) -> float:
    """Return a weighted AP load score from policy configuration."""
    if not isinstance(ap, Mapping):
        raise TypeError("ap must be a mapping")
    weights = config["load_weights"]
    missing = set(_LOAD_METRICS).difference(weights)
    if missing:
        raise ValueError(f"Missing load weights: {', '.join(sorted(missing))}")

    max_clients = _number(config["clients_max_per_ap"], "clients_max_per_ap")
    clients = ap.get("client_count")
    if clients is None:
        clients = ap.get("clients")
        if isinstance(clients, Real) and not isinstance(clients, bool):
            pass
        elif isinstance(clients, (list, tuple, set)):
            clients = len(clients)
    clients = _number(clients, "client_count")
    if max_clients == 0:
        raise ValueError("clients_max_per_ap must be positive")

    throughput = _number(ap.get("throughput_mbps"), "throughput_mbps")
    capacity = _number(ap.get("capacity_mbps"), "capacity_mbps")
    if capacity == 0:
        raise ValueError("capacity_mbps must be positive")

    components = {
        "clients": min(clients / max_clients, 1.0),
        "throughput": min(throughput / capacity, 1.0),
        "channel_use": min(
            _number(ap.get("channel_utilisation"), "channel_utilisation"),
            1.0,
        ),
        "retransmissions": min(
            _number(ap.get("retransmission_rate"), "retransmission_rate"),
            1.0,
        ),
    }
    clean_weights = {
        name: _number(weights[name], f"load_weights.{name}")
        for name in _LOAD_METRICS
    }
    weight_total = sum(clean_weights.values())
    if weight_total <= 0:
        raise ValueError("load weights must sum to a positive value")
    return sum(
        clean_weights[name] * components[name] for name in _LOAD_METRICS
    ) / weight_total
