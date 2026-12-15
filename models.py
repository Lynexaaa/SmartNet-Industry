"""Shared data models for the adaptive wireless network."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass
class Equipement:
    id: str
    type: str
    zone: str
    x_m: float
    y_m: float
    ap: str
    vlan: int
    alimentation: str
    debit_kbps: float | None
    latence_ms: float | None
    frequence_s: int | None
    mobilite: str
    criticite: int
    mode_acces: str
    alarm_capable: bool


@dataclass
class AP:
    id: str
    zone: str
    ssid: str
    channel: int
    vlan: int
    switch_port: str
    initial_clients: int
    position_m: tuple[float, float]
    radius_m: float


@dataclass
class Flux:
    id: str
    source: str
    destination: str
    type: Literal["ethernet", "wifi"]
    vlan: int | None = None
    source_port: str | None = None
    destination_port: str | None = None


@dataclass
class Recommandation:
    id: str
    fonction: str
    severite: str
    justification: str
    statut: str
    horodatage: datetime
