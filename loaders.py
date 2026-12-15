"""Load project settings and data files."""

import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parent
PARAMS_PATH = ROOT / "config" / "params.yaml"
CATALOGUE_PATH = ROOT / "data" / "catalogue.csv"
TOPOLOGIE_PATH = ROOT / "data" / "topologie.json"
CATALOGUE_COLUMNS = (
    "id",
    "type",
    "zone",
    "x_m",
    "y_m",
    "ap",
    "vlan",
    "alimentation",
    "debit_kbps",
    "latence_ms",
    "frequence_s",
    "mobilite",
    "criticite",
    "mode_acces",
    "alarm_capable",
)


def load_params() -> dict[str, Any]:
    """Read and return the project parameters."""
    with PARAMS_PATH.open(encoding="utf-8") as params_file:
        params = yaml.safe_load(params_file)
    if not isinstance(params, dict):
        raise ValueError(f"Expected a YAML mapping in {PARAMS_PATH}")
    return params


def load_catalogue() -> pd.DataFrame:
    """Read the catalogue, check its columns, and return a DataFrame."""
    catalogue = pd.read_csv(
        CATALOGUE_PATH,
        true_values=["true"],
        false_values=["false"],
    )
    actual_columns = tuple(catalogue.columns)
    if actual_columns != CATALOGUE_COLUMNS:
        raise ValueError(
            "Invalid catalogue columns: "
            f"expected {CATALOGUE_COLUMNS}, got {actual_columns}"
        )
    return catalogue


def load_topologie() -> dict[str, Any]:
    """Read and return the network topology."""
    with TOPOLOGIE_PATH.open(encoding="utf-8") as topology_file:
        topology = json.load(topology_file)
    if not isinstance(topology, dict):
        raise ValueError(f"Expected a JSON object in {TOPOLOGIE_PATH}")
    required_keys = {"nodes", "links", "packet_tracer_notes"}
    missing_keys = required_keys.difference(topology)
    if missing_keys:
        raise ValueError(
            f"Topology is missing required keys: {', '.join(sorted(missing_keys))}"
        )
    return topology
