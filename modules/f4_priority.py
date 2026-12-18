"""F4 traffic priorities and queue simulation."""

import math
import random
from collections import deque
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from numbers import Real
from typing import Any

import simpy

from loaders import load_catalogue, load_params


_TYPE_CLASSES = {
    "alarm": "P0",
    "alarms": "P0",
    "alarme": "P0",
    "security_alarm": "P0",
    "security_alarms": "P0",
    "security_alert": "P0",
    "security_alerts": "P0",
    "machine": "P1",
    "machines": "P1",
    "agv": "P1",
    "agvs": "P1",
    "sensor": "P2",
    "sensors": "P2",
    "capteur": "P2",
    "capteurs": "P2",
    "terminal": "P2",
    "terminals": "P2",
    "technician_terminal": "P2",
    "technician_terminals": "P2",
    "camera": "P3",
    "cameras": "P3",
    "video": "P3",
    "update": "P3",
    "updates": "P3",
}
_ALARM_TYPES = {
    "alarm",
    "alarms",
    "alarme",
    "security_alarm",
    "security_alarms",
    "security_alert",
    "security_alerts",
}
_CAMERA_TYPES = {"camera", "cameras"}


def _validate_time(value: Real, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, Real)
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{name} must be a finite non-negative number of seconds")
    return float(value)


def _rule_class(
    rules: Mapping[str, Any],
    rule_name: str,
    value: Any,
    classes: Mapping[str, Any],
) -> str | None:
    if value is None:
        return None
    mapping = rules.get(rule_name, {})
    if not isinstance(mapping, Mapping):
        raise TypeError(f"rules[{rule_name!r}] must be a mapping")
    match = mapping.get(value)
    if match is None:
        match = mapping.get(str(value))
    if match is None:
        return None
    class_name = str(match).upper()
    if class_name not in classes:
        raise ValueError(f"Unknown F4 class in {rule_name} rule: {match!r}")
    return class_name


def _normalize_type(value: Any) -> str:
    return str(value).strip().lower().replace("-", "_").replace(" ", "_")


def _flow_types(flow: Mapping[str, Any]) -> list[str]:
    fields = (
        "traffic_type",
        "traffic",
        "event_type",
        "type",
        "equipment_type",
    )
    return [
        _normalize_type(flow[field])
        for field in fields
        if flow.get(field) is not None
    ]


def _class_details(class_name: str, classes: Mapping[str, Any]) -> dict[str, Any]:
    rule = classes[class_name]
    dscp = rule["dscp"]
    if class_name == "P0":
        share = None
        cap = rule["cap_percent"]
    elif class_name in {"P1", "P2"}:
        share = rule["reserved_percent"]
        cap = None
    else:
        share = rule["normal_share_approx_percent"]
        cap = rule["congestion_cap_approx_percent"]
    return {
        "class": class_name,
        "dscp": dscp["name"],
        "dscp_decimal": dscp["decimal"],
        "wmm_category": rule["wmm"],
        "guaranteed_share_percent": share,
        "cap_percent": cap,
    }


def classer_flux(
    flux: Mapping[str, Any],
    *,
    regles: Mapping[str, Any] | None = None,
    alarmes_actives: Mapping[str, Real] | None = None,
    temps_s: Real = 0,
) -> dict[str, Any]:
    """Classify a flow and promote same-zone cameras during the alarm window.

    Args:
        flux: Flow fields, including any available type, zone, VLAN, IP, and port.
        regles: Optional VLAN, IP, and port mappings to F4 class names.
        alarmes_actives: Map of zone to alarm activation time in seconds.
        temps_s: Current simulation time in seconds.

    Returns:
        Classification, DSCP, WMM, and queue-allocation metadata.
    """
    if not isinstance(flux, Mapping):
        raise TypeError("flux must be a mapping")
    if regles is None:
        regles = {}
    if not isinstance(regles, Mapping):
        raise TypeError("regles must be a mapping")
    if alarmes_actives is None:
        alarmes_actives = {}
    if not isinstance(alarmes_actives, Mapping):
        raise TypeError("alarmes_actives must map zones to activation times")

    current_time = _validate_time(temps_s, "temps_s")
    active_since = {
        zone: _validate_time(start_time, f"alarmes_actives[{zone!r}]")
        for zone, start_time in alarmes_actives.items()
    }
    params = load_params()["f4"]
    classes = params["classes"]

    vlan = flux.get("vlan")
    source_ip = flux.get("source_ip", flux.get("ip"))
    port = flux.get("port", flux.get("destination_port"))
    selectors = (
        ("vlan", vlan),
        ("ip", source_ip),
        ("port", port),
    )
    class_name = None
    classified_by = "default"
    for selector, value in selectors:
        class_name = _rule_class(regles, selector, value, classes)
        if class_name is not None:
            classified_by = selector
            break

    types = _flow_types(flux)
    if class_name is None:
        if any(flow_type in _ALARM_TYPES for flow_type in types):
            class_name = "P0"
            classified_by = "type"
        else:
            for flow_type in types:
                class_name = _TYPE_CLASSES.get(flow_type)
                if class_name is not None:
                    classified_by = "type"
                    break
    if class_name is None:
        class_name = "P2"

    promoted_until = None
    zone = flux.get("zone")
    is_camera = any(flow_type in _CAMERA_TYPES for flow_type in types)
    promotion = params["alarm_camera_promotion"]
    if (
        class_name == promotion["from"]
        and is_camera
        and zone in active_since
    ):
        start_time = active_since[zone]
        promoted_until = start_time + promotion["duration_s"]
        if start_time <= current_time < promoted_until:
            class_name = promotion["to"]
            classified_by = "alarm_camera_promotion"
        else:
            promoted_until = None

    result = _class_details(class_name, classes)
    result["classified_by"] = classified_by
    result["promoted_until_s"] = promoted_until
    return result


@dataclass(frozen=True)
class _Packet:
    arrival_s: float
    class_name: str
    size_bytes: int
    source_id: str
    is_alarm: bool = False

    @property
    def size_bits(self) -> int:
        return self.size_bytes * 8


class _BottleneckLink:
    def __init__(
        self,
        environment: simpy.Environment,
        discipline: str,
        capacity_bps: float,
        weights: Mapping[str, float],
        p0_cap_bps: float,
        p3_cap_bps: float,
        congested: bool,
        queue_limit: int,
    ) -> None:
        self.environment = environment
        self.discipline = discipline
        self.capacity_bps = capacity_bps
        self.weights = weights
        self.p0_cap_bps = p0_cap_bps
        self.p3_cap_bps = p3_cap_bps
        self.congested = congested
        self.queue_limit = queue_limit
        self.fifo_queue = deque()
        self.queues = {name: deque() for name in ("P0", "P1", "P2", "P3")}
        self.generated = {name: 0 for name in self.queues}
        self.dropped = {name: 0 for name in self.queues}
        self.delays = {name: [] for name in self.queues}
        self.service_history = {name: deque() for name in self.queues}
        self.service_starts = []
        self.alarm_deliveries = []
        self.current_weights = {name: 0.0 for name in ("P1", "P2", "P3")}
        self.waiting_event = None
        environment.process(self._serve())

    def _queue_size(self) -> int:
        if self.discipline == "fifo":
            return len(self.fifo_queue)
        return sum(len(queue) for queue in self.queues.values())

    def _append(self, packet: _Packet) -> None:
        if self.discipline == "fifo":
            self.fifo_queue.append(packet)
        else:
            self.queues[packet.class_name].append(packet)

    def enqueue(self, packet: _Packet) -> None:
        self.generated[packet.class_name] += 1
        if self._queue_size() >= self.queue_limit:
            if self.discipline == "fifo":
                self.dropped[packet.class_name] += 1
                return
            packet_rank = ("P0", "P1", "P2", "P3").index(packet.class_name)
            worst = next(
                (
                    name
                    for name in ("P3", "P2", "P1", "P0")
                    if self.queues[name]
                ),
                None,
            )
            if worst is None or packet_rank >= (
                ("P0", "P1", "P2", "P3").index(worst)
            ):
                self.dropped[packet.class_name] += 1
                return
            evicted = self.queues[worst].pop()
            self.dropped[evicted.class_name] += 1
        self._append(packet)
        if self.waiting_event is not None and not self.waiting_event.triggered:
            self.waiting_event.succeed()

    def _prune_history(self) -> None:
        now = self.environment.now
        for records in self.service_history.values():
            while records and records[0][0] <= now - 1.0:
                records.popleft()

    def _within_cap(self, class_name: str, packet: _Packet) -> bool:
        if class_name == "P0":
            cap_bps = self.p0_cap_bps
        elif class_name == "P3" and self.congested:
            cap_bps = self.p3_cap_bps
        else:
            return True
        used_bits = sum(bits for _, bits in self.service_history[class_name])
        return used_bits + packet.size_bits <= cap_bps

    def _select_priority_packet(self) -> _Packet | None:
        self._prune_history()
        if self.queues["P0"] and self._within_cap("P0", self.queues["P0"][0]):
            return self.queues["P0"].popleft()

        eligible = [
            name
            for name in ("P1", "P2", "P3")
            if self.queues[name]
            and self._within_cap(name, self.queues[name][0])
        ]
        if not eligible:
            return None
        total_weight = sum(self.weights[name] for name in eligible)
        for name in eligible:
            self.current_weights[name] += self.weights[name]
        selected = max(
            eligible,
            key=lambda name: (
                self.current_weights[name],
                -("P1", "P2", "P3").index(name),
            ),
        )
        self.current_weights[selected] -= total_weight
        return self.queues[selected].popleft()

    def _next_cap_delay(self) -> float:
        releases = []
        for class_name, cap_bps in (
            ("P0", self.p0_cap_bps),
            ("P3", self.p3_cap_bps if self.congested else None),
        ):
            if cap_bps is None or not self.queues[class_name]:
                continue
            self._prune_history()
            records = self.service_history[class_name]
            needed_bits = (
                sum(bits for _, bits in records)
                + self.queues[class_name][0].size_bits
                - cap_bps
            )
            released_bits = 0
            for completed_at, bits in records:
                released_bits += bits
                if released_bits >= needed_bits:
                    releases.append(completed_at + 1.0)
                    break
        if not releases:
            return 0.001
        return max(0.000001, min(releases) - self.environment.now)

    def _serve(self):
        while True:
            if self._queue_size() == 0:
                self.waiting_event = self.environment.event()
                yield self.waiting_event
                self.waiting_event = None
                continue

            if self.discipline == "fifo":
                packet = self.fifo_queue.popleft()
            else:
                packet = self._select_priority_packet()
            if packet is None:
                self.waiting_event = self.environment.event()
                timeout = self.environment.timeout(self._next_cap_delay())
                yield self.waiting_event | timeout
                self.waiting_event = None
                continue

            service_start = self.environment.now
            delayed_by_lower_class = packet.is_alarm and any(
                class_name != "P0"
                and packet.arrival_s <= started_at < service_start
                for class_name, started_at in self.service_starts
            )
            self.service_starts.append((packet.class_name, service_start))
            yield self.environment.timeout(packet.size_bits / self.capacity_bps)
            self.delays[packet.class_name].append(
                self.environment.now - packet.arrival_s
            )
            self.service_history[packet.class_name].append(
                (self.environment.now, packet.size_bits)
            )
            if packet.is_alarm:
                self.alarm_deliveries.append(
                    {
                        "delay_ms": (self.environment.now - packet.arrival_s) * 1000,
                        "delayed_by_lower_class": delayed_by_lower_class,
                    }
                )


def _profile_rate_mbps(params: Mapping[str, Any], profile: str) -> float:
    minimum_kbps = params["catalogue"]["profiles"][profile]["debit_kbps"][0]
    return float(minimum_kbps) / 1000


def _add_stream(
    packets: list[_Packet],
    rng: random.Random,
    source_id: str,
    flow_type: str,
    zone: str,
    rate_mbps: float,
    duration_s: float,
    alarm_zone: str,
    alarm_start_s: float,
    promotion_duration_s: float,
) -> None:
    flow = {"type": flow_type, "zone": zone}
    base_class = classer_flux(flow)["class"]
    promoted_class = base_class
    if flow_type == "camera" and zone == alarm_zone:
        promoted_class = classer_flux(
            flow,
            alarmes_actives={alarm_zone: alarm_start_s},
            temps_s=alarm_start_s,
        )["class"]

    packet_size = 1200
    interval_s = packet_size * 8 / (rate_mbps * 1_000_000)
    arrival_s = rng.uniform(0, interval_s)
    promotion_end_s = alarm_start_s + promotion_duration_s
    while arrival_s < duration_s:
        class_name = (
            promoted_class
            if alarm_start_s <= arrival_s < promotion_end_s
            else base_class
        )
        packets.append(
            _Packet(arrival_s, class_name, packet_size, source_id)
        )
        arrival_s += interval_s


def _build_s5_workload(seed: int, duration_s: float, params: Mapping[str, Any]):
    catalogue = load_catalogue()
    rng = random.Random(seed)
    camera_rows = catalogue.loc[catalogue["type"].eq("camera")].to_dict(
        orient="records"
    )
    if len(camera_rows) != 4:
        raise ValueError("S5 requires the four cameras in the catalogue")

    alarm_zone = "stockage"
    alarm_start_s = rng.uniform(0.02, min(0.1, duration_s * 0.2))
    promotion_duration_s = params["f4"]["alarm_camera_promotion"]["duration_s"]
    alarm_rate_per_s = 0.5
    alarm_times = [alarm_start_s]
    next_alarm_s = alarm_start_s
    while True:
        next_alarm_s += rng.expovariate(alarm_rate_per_s)
        if next_alarm_s >= duration_s:
            break
        alarm_times.append(next_alarm_s)

    packets = []
    offered_rates = []
    camera_rates = {}
    for row in camera_rows:
        rate_mbps = rng.uniform(2, 8)
        camera_rates[row["id"]] = rate_mbps
        offered_rates.append(rate_mbps)
        _add_stream(
            packets,
            rng,
            row["id"],
            "camera",
            row["zone"],
            rate_mbps,
            duration_s,
            alarm_zone,
            alarm_start_s,
            promotion_duration_s,
        )

    profile_types = {
        "machine": "machine",
        "agv": "agv",
        "capteur": "sensor",
        "terminal": "terminal",
    }
    for row in catalogue.to_dict(orient="records"):
        profile = profile_types.get(row["type"])
        if profile is None:
            continue
        rate_mbps = _profile_rate_mbps(params, profile)
        offered_rates.append(rate_mbps)
        _add_stream(
            packets,
            rng,
            row["id"],
            profile,
            row["zone"],
            rate_mbps,
            duration_s,
            alarm_zone,
            alarm_start_s,
            promotion_duration_s,
        )

    update_rate_mbps = 0.1
    offered_rates.append(update_rate_mbps)
    _add_stream(
        packets,
        rng,
        "UPDATE-01",
        "update",
        "production",
        update_rate_mbps,
        duration_s,
        alarm_zone,
        alarm_start_s,
        promotion_duration_s,
    )

    for number, arrival_s in enumerate(alarm_times, start=1):
        packets.append(
            _Packet(
                arrival_s,
                classer_flux(
                    {"type": "security_alarm", "zone": alarm_zone}
                )["class"],
                128,
                f"ALARM-{number:02d}",
                is_alarm=True,
            )
        )
    packets.sort(key=lambda packet: packet.arrival_s)

    offered_mbps = sum(offered_rates) + (
        alarm_rate_per_s * 128 * 8 / 1_000_000
    )
    promoted_cameras = [
        row["id"] for row in camera_rows if row["zone"] == alarm_zone
    ]
    return packets, {
        "alarm_zone": alarm_zone,
        "alarm_times_s": alarm_times,
        "camera_rates_mbps": camera_rates,
        "promoted_cameras": promoted_cameras,
        "promotion_duration_s": promotion_duration_s,
        "offered_load_mbps": offered_mbps,
    }


def _feed_packets(environment: simpy.Environment, link: _BottleneckLink, packets):
    previous_arrival_s = 0.0
    for packet in packets:
        yield environment.timeout(max(0.0, packet.arrival_s - previous_arrival_s))
        link.enqueue(packet)
        previous_arrival_s = packet.arrival_s


def _run_discipline(
    packets: list[_Packet],
    discipline: str,
    params: Mapping[str, Any],
    capacity_mbps: float,
    congested: bool,
):
    f4_params = params["f4"]
    classes = f4_params["classes"]
    weights = {
        name: classes[name]["reserved_percent"]
        if name in {"P1", "P2"}
        else classes[name]["normal_share_approx_percent"]
        for name in ("P1", "P2", "P3")
    }
    environment = simpy.Environment()
    link = _BottleneckLink(
        environment,
        discipline,
        capacity_mbps * 1_000_000,
        weights,
        capacity_mbps
        * 1_000_000
        * classes["P0"]["cap_percent"]
        / 100,
        capacity_mbps
        * 1_000_000
        * classes["P3"]["congestion_cap_approx_percent"]
        / 100,
        congested,
        queue_limit=64,
    )
    environment.process(_feed_packets(environment, link, packets))
    environment.run()

    results = {}
    for class_name in ("P0", "P1", "P2", "P3"):
        delays = sorted(link.delays[class_name])
        generated = link.generated[class_name]
        delivered = len(delays)
        lost = link.dropped[class_name]
        percentile_index = max(0, math.ceil(0.95 * delivered) - 1)
        results[class_name] = {
            "generated": generated,
            "delivered": delivered,
            "lost": lost,
            "delivery_rate": delivered / generated if generated else 1.0,
            "mean_delay_ms": (
                1000 * sum(delays) / delivered if delivered else 0.0
            ),
            "p95_delay_ms": (
                1000 * delays[percentile_index] if delivered else 0.0
            ),
            "loss_rate": lost / generated if generated else 0.0,
        }

    alarm_count = sum(packet.is_alarm for packet in packets)
    alarm_delays = [item["delay_ms"] for item in link.alarm_deliveries]
    alarm_stats = {
        "generated": alarm_count,
        "delivered": len(alarm_delays),
        "delivery_rate": (
            len(alarm_delays) / alarm_count if alarm_count else 1.0
        ),
        "max_delay_ms": max(alarm_delays, default=0.0),
        "served_first": (
            len(alarm_delays) == alarm_count
            and not any(
                item["delayed_by_lower_class"]
                for item in link.alarm_deliveries
            )
        ),
    }
    return results, alarm_stats


def simuler_file(
    seed: int | None = None,
    duration_s: float = 2.0,
    capacity_mbps: Real | None = None,
    p0_cap_percent: Real | None = None,
) -> dict[str, Any]:
    """Compare FIFO and D9 priority service on the S5 AP uplink.

    Args:
        seed: Random seed shared by both disciplines.
        duration_s: Offered-traffic duration before queued packets drain.
        capacity_mbps: Optional AP uplink capacity override.
        p0_cap_percent: Optional P0 service cap override.

    Returns:
        Per-class metrics and S5 alarm and camera-promotion metadata.
    """
    if seed is None:
        seed = load_params()["catalogue"]["seed"]
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    duration_s = _validate_time(duration_s, "duration_s")
    if duration_s <= 0:
        raise ValueError("duration_s must be greater than zero")

    params = deepcopy(load_params())
    if capacity_mbps is None:
        capacity_mbps = float(params["f4"]["ap_uplink_capacity_mbps"])
    elif (
        isinstance(capacity_mbps, bool)
        or not isinstance(capacity_mbps, Real)
        or not math.isfinite(capacity_mbps)
        or capacity_mbps <= 0
    ):
        raise ValueError("capacity_mbps must be a finite positive number")
    else:
        capacity_mbps = float(capacity_mbps)

    if p0_cap_percent is None:
        p0_cap_percent = float(params["f4"]["classes"]["P0"]["cap_percent"])
    elif (
        isinstance(p0_cap_percent, bool)
        or not isinstance(p0_cap_percent, Real)
        or not math.isfinite(p0_cap_percent)
        or not 0 < p0_cap_percent <= 100
    ):
        raise ValueError("p0_cap_percent must be between 0 and 100")
    else:
        p0_cap_percent = float(p0_cap_percent)

    params["f4"]["ap_uplink_capacity_mbps"] = capacity_mbps
    params["f4"]["classes"]["P0"]["cap_percent"] = p0_cap_percent
    if capacity_mbps <= 0:
        raise ValueError("F4 AP uplink capacity must be positive")
    packets, metadata = _build_s5_workload(seed, duration_s, params)
    congestion_limit = params["f1"]["load_thresholds"]["congestion"]
    congested = (
        metadata["offered_load_mbps"] / capacity_mbps >= congestion_limit
    )
    fifo_results, fifo_alarms = _run_discipline(
        packets, "fifo", params, capacity_mbps, congested
    )
    priority_results, priority_alarms = _run_discipline(
        packets, "priority", params, capacity_mbps, congested
    )
    latency_target_ms = params["f4"]["targets"]["p0_p1_max_latency_ms"]
    metadata.update(
        {
            "capacity_mbps": capacity_mbps,
            "p0_cap_percent": p0_cap_percent,
            "duration_s": duration_s,
            "congested": congested,
            "p3_limit_mbps": (
                capacity_mbps
                * params["f4"]["classes"]["P3"][
                    "congestion_cap_approx_percent"
                ]
                / 100
                if congested
                else None
            ),
            "alarm_served_first_within_100ms": (
                priority_alarms["served_first"]
                and priority_alarms["max_delay_ms"] <= latency_target_ms
            ),
            "p1_delay_target_met": (
                priority_results["P1"]["mean_delay_ms"] <= latency_target_ms
            ),
            "latency_target_ms": latency_target_ms,
            "video_degraded_first": (
                priority_results["P3"]["loss_rate"]
                > max(
                    priority_results["P0"]["loss_rate"],
                    priority_results["P1"]["loss_rate"],
                )
            ),
            "alarm_metrics": {
                "fifo": fifo_alarms,
                "priority": priority_alarms,
            },
        }
    )
    return {
        "seed": seed,
        "fifo": fifo_results,
        "priority": priority_results,
        "metadata": metadata,
    }
