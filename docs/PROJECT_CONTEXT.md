# Project Context

## Project

**Adaptive Wireless Network for Smart Industry** models one adaptive wireless
network for a smart factory. Cisco Packet Tracer provides the network proof,
one Python decision engine provides policies F1–F4, and a Streamlit dashboard
shows measurements and recommendations. F1–F4 are policies of the same engine
in `decision_engine.py`, not separate projects: they share one inventory, one
set of measurements, one knowledge base, and one interface.

## Architecture

The five project layers are:

1. **Field equipment:** 50 devices: 24 IoT sensors, 6 machines, 4 AGVs,
   4 cameras, 8 technician terminals, and 2 servers.
2. **Wireless access:** 3 Wi-Fi access points and 2 logical IoT gateways.
3. **Wired network and servers:** R1 (Cisco 2911), SW1 (Cisco 2960),
   SRV-SUPERV, and SRV-DATA.
4. **Adaptive decision engine:** F1 load optimization; F2 technology choice;
   F3 failure detection and recovery; F4 traffic priority; shared measurement
   collection and a knowledge base.
5. **Supervision:** Streamlit dashboard.

## Decision loop and operating modes

The engine follows the MAPE-K loop (D5): Monitor every 10 seconds, Analyze,
Plan, and Recommend/Execute, around shared knowledge. The period is configured
as `monitoring_period_s` in `config/params.yaml`. The knowledge base holds the
inventory, thresholds, technology notes, QoS rules, and history. In default
recommendation mode, a technician reviews and validates or rejects a
recommendation. In simulation mode, the recommendation is applied to the model
so measurements can be compared before and after.

## Scope and limitations

Packet Tracer cannot natively simulate Zigbee, BLE, or LoRaWAN. Represent these
as logical gateways and model their properties in Python. F2 recommends a
technology; it does not reconfigure a radio. This is a virtual simulation, not
a physical deployment.

## Responsibilities

- **Yomna:** Python algorithms F1–F4, Streamlit, KPI graphs, and report parts
  1–4 and 6.
- **Maram:** network architecture, Packet Tracer, scenarios, tests, KPI
  measurement, and report parts 5 and 7.

## Repository layout

- `config/params.yaml` — single source of truth for all project counts,
  measurements, thresholds, weights, scenario inputs, and KPI targets. Load
  values from this file; do not duplicate numeric parameters in code.
- `data/` — shared inventory (`catalogue.csv`) and topology (`topologie.json`).
- `modules/` — the F1–F4 policy modules.
- `decision_engine.py` — shared engine coordinating the four policies.
- `simulate.py` — simulation and scenario entry point.
- `app.py` — Streamlit supervision dashboard.
- `docs/` — project context, D1–D9 reference diagrams, roadmap, and reports.
- `tests/` — automated checks.
- `results/` — generated measurements and figures.

The reference diagrams and roadmap are currently stored directly in `docs/`.
When a diagram and the roadmap disagree, follow the diagram; record each
conflict and the selected value in `config/params.yaml`.
