# Project Context

## Project and source authority

**Adaptive Wireless Network for Smart Industry** models one adaptive wireless
network for a smart factory. Cisco Packet Tracer provides the network proof,
one Python decision engine provides policies F1-F4, and a Streamlit dashboard
shows measurements and recommendations. F1-F4 are policies of the same
engine in `decision_engine.py`; they share one inventory, measurements,
knowledge base, and interface.

Source priority: Maram's Packet Tracer plan (14 December 2026) governs
topology, names, VLANs, SSIDs, channels, addressing, switch ports, initial AP
loads, and device counts. Diagrams govern factory geometry, use cases UC1-UC9,
the MAPE-K loop, and F1-F4 flowchart rules. The roadmap PDF follows those
sources. Record conflicts and selected values in `config/params.yaml`; if
sources disagree outside this priority, stop and ask before editing.

## Architecture

1. **Field equipment:** 50 devices: 24 IoT sensors, 6 machines, 4 AGVs,
   4 cameras, 8 technician terminals, 2 servers, and 2 IoT gateways.
2. **Wireless access:** AP-PROD (SSID INDUSTRIE-PROD, channel 1, VLAN 10),
   AP-STOCK (INDUSTRIE-STOCK, channel 6, VLAN 20), AP-SUP
   (INDUSTRIE-SUP, channel 11, VLAN 30), plus GW-IOT-1 (IOT-GW1, channel 3)
   and GW-IOT-2 (IOT-GW2, channel 9). All five are Access Point-PT and take
   no IP address. Security is WPA2-PSK with AES; do not store the key.
3. **Wired network and servers:** SW-CORE is a Layer 3 switch for inter-VLAN
   routing and DHCP, with ports `GigabitEthernet1/0/x`. SRV-01 provides
   monitoring at 192.168.30.10; SRV-02 provides data at 192.168.30.11.
   D3 shows R1 + SW1 + ACL; superseded by SW-CORE in Maram's model, to validate with Maram.
4. **Adaptive decision engine:** F1 load optimization; F2 technology choice;
   F3 failure detection and recovery; F4 traffic priority; shared measurement
   collection and a knowledge base.
5. **Supervision:** Streamlit dashboard.

## Zone inventory and network

| Equipment | Production | Stockage | Supervision | Total |
|---|---:|---:|---:|---:|
| IoT sensors | 12 | 8 | 4 | 24 |
| Machines | 4 | 2 | 0 | 6 |
| AGVs | 2 | 2 | 0 | 4 |
| Cameras | 2 | 1 | 1 | 4 |
| Technician terminals | 2 | 1 | 5 | 8 |
| Servers | 0 | 0 | 2 | 2 |
| IoT gateways | 0 | 0 | 2 | 2 |
| **Total** | **22** | **14** | **14** | **50** |

The 50-device total excludes the three Wi-Fi APs and the switch. Initial AP
loads are AP-PROD 10 clients, AP-STOCK 6, and AP-SUP 6. The 8-client overload
threshold is to be confirmed on the Python side.

VLANs are 10 PRODUCTION (192.168.10.0/24), 20 STOCKAGE
(192.168.20.0/24), 30 SUPERVISION (192.168.30.0/24, including servers),
40 IOT (192.168.40.0/24), and 99 ADMIN (192.168.99.0/24, unused).
Gateways use `.1`; DHCP is `.21`-`.254` with `.1`-`.20` excluded, except
ADMIN which has no DHCP. DNS is 192.168.30.10.

**Name mapping:** AP1 = AP-PROD; AP2 = AP-STOCK; AP3 = AP-SUP; SRV-SUPERV = SRV-01; SRV-DATA = SRV-02; SSID USINE-WIFI is replaced by one SSID per zone.

All Packet Tracer sensors connect over Wi-Fi to their gateway: GW-IOT-1
serves 12 production sensors; GW-IOT-2 serves 8 stockage and 4 supervision
sensors. Zigbee, BLE, and LoRaWAN are per-sensor labels in
`equipements_usine.csv` and the Python model, not simulated radio links.

## Decision loop and scenarios

The engine follows the MAPE-K loop (D5): Monitor every 10 seconds, Analyze,
Plan, and Recommend/Execute around shared knowledge. F3 probes use their own
timer, separate from the MAPE-K cycle. The knowledge base holds the inventory,
thresholds, technology notes, QoS rules, and history. In default recommendation
mode, a technician validates or rejects a recommendation. In simulation mode,
the recommendation is applied to the model and measurements are compared
before and after. The selected F3 plan follows D8: 3 failed probes at 10-second
intervals against the 30-second target. A fixed 15-second reconnection delay
is used for MTTR.

Keep scenarios S1-S5 as defined in the project plan. Our S1 (F1 load
imbalance, initial loads 10/6/6) maps to Maram's S2. Our S3 (AP-STOCK failure
by shutting Gi1/0/2, losing 6 clients) maps to her S3. Our S2 (sensor
technology choice), S4 (server-link failure), and S5 (alarm during video) are
not in her document.

## Scope, responsibilities, and repository

Packet Tracer cannot simulate Zigbee, BLE, or LoRaWAN; these remain logical
gateway connections and Python model labels. F2 recommends a technology and
never reconfigures a radio. This is a virtual simulation, not a deployment.

- **Yomna:** Python algorithms F1-F4, Streamlit, KPI graphs, and report parts
  1-4 and 6.
- **Maram:** network architecture, Packet Tracer, scenarios, tests, KPI
  measurement, and report parts 5 and 7.

- `config/params.yaml` is the single source of numeric project parameters.
- `data/` — shared inventory (`catalogue.csv`) and topology (`topologie.json`).
- `modules/` — F1-F4 policy modules; `decision_engine.py` coordinates them.
- `simulate.py` — simulation entry point; `app.py` — Streamlit dashboard.
- `docs/` — project context, reference diagrams, roadmap, and reports.
- `tests/` — automated checks; `results/` — measurements and figures.
Code style: follow docs/CODE_STYLE.md for every task.
