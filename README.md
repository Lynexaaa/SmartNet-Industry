# Adaptive Wireless Network for Smart Industry

**Résumé (français).** Ce projet modélise un réseau sans fil adaptatif pour une usine intelligente de 50 équipements répartis en trois zones (production, stockage, supervision).
Cisco Packet Tracer fournit la preuve réseau ; un moteur de décision Python applique quatre politiques (F1 à F4) ; un tableau de bord Streamlit affiche les mesures et les recommandations.
F1 équilibre la charge des points d'accès, F2 recommande la technologie sans fil, F3 détecte les pannes et propose une reprise, F4 priorise le trafic.
Il s'agit d'une simulation virtuelle, pas d'un déploiement : le moteur recommande, un technicien valide.
Auteures : Yomna (algorithmes Python, Streamlit, KPI) et Maram (architecture réseau, Packet Tracer, tests).

---

## 1. What the project is

The project models one adaptive wireless network for a smart factory.

- **Cisco Packet Tracer** provides the network proof (topology, VLANs, SSIDs, scenarios).
- **One Python decision engine** (`decision_engine.py`) applies four policies on the same inventory, measurements, knowledge base and interface:
  - **F1** load balancing between access points;
  - **F2** wireless technology choice (Wi-Fi, BLE, Zigbee, LoRaWAN, 4G/5G);
  - **F3** failure detection and recovery;
  - **F4** traffic priority.
- **A Streamlit dashboard** (`app.py`) shows the measurements and the recommendations.

The engine follows the MAPE-K loop (Monitor, Analyze, Plan, Execute, around shared Knowledge). In the default mode a technician accepts or rejects each recommendation. In simulation mode the recommendation is applied to the model and the measurements are compared before and after.

## 2. Architecture (5 layers)

![Layered architecture](docs/diagrams/D1_architecture_en_couches.png)

1. **Field equipment:** 50 devices (24 IoT sensors, 6 machines, 4 AGVs, 4 cameras, 8 technician terminals, 2 servers, 2 IoT gateways).
2. **Wireless access:** three Wi-Fi access points (AP-PROD, AP-STOCK, AP-SUP) and two IoT gateways, with one SSID and one VLAN per zone.
3. **Wired network and servers:** the Layer-3 switch SW-CORE (inter-VLAN routing and DHCP), the monitoring server SRV-01 and the data server SRV-02.
4. **Adaptive decision engine:** F1 to F4, measurement collection and a knowledge base.
5. **Supervision:** the Streamlit dashboard.

## 3. Installation

Requirements: Python 3.11.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On Linux or macOS, activate with `source .venv/bin/activate`.

## 4. Run

```powershell
streamlit run app.py
python kpi.py
```

- `streamlit run app.py` opens the dashboard (overview, F1, F2, F3, F4 and journal pages). Use the scenario selector in the sidebar to switch between the baseline and the scenarios S1 to S5.
- `python kpi.py` runs the scenarios with seed 42 and writes `results/kpi_table.csv` (including the Python/Packet Tracer coherence column), `results/kpi_dashboard.png` and `results/kpi_summary.md`.

Packet Tracer exports and reports:

```powershell
python scripts/pt_export.py
python scripts/f3_report.py
```

- `scripts/pt_export.py` writes the instructions to apply in Packet Tracer (`results/pt_instructions_S1.csv`, `_S3.csv`, `_S5.csv`). It does not write the KPI table: only `kpi.py` does.
- `scripts/f3_report.py` writes the F3 results (`results/f3_s3.csv`, `results/f3_s4.csv`) and `results/pt_instructions_S3.csv`; the failure instant is the same as in the dashboard, so MTTD is 10 s and MTTR 25 s everywhere.

## 5. Tests

```powershell
python -m pytest -q
```

The suite covers the four policies, the engine, the dashboard pages, the KPIs and the Python/Packet Tracer consistency. The Packet Tracer comparison (touched equipment, then clients per AP) is skipped («non mesuré») until the state files `data/pt_state_after_<scenario>.csv` exist; the per-AP count also needs a complete file listing all 22 Wi-Fi clients.

## 6. Repository structure

```text
config/params.yaml     single source of the numeric parameters
data/                  shared inventory (catalogue.csv) and topology (topologie.json)
modules/               the four policy modules F1 to F4 and shared metrics
decision_engine.py     coordinates the four policies
simulate.py            simulation entry point and scenario states
app.py                 Streamlit dashboard
pages_ui/              one dashboard page per function
kpi.py                 KPI table, dashboard figure and summary
scripts/               Packet Tracer export and F3 report
maquette_packet_tracer/  Packet Tracer maquette and scenarios (Maram)
docs/                  project context, reference diagrams (docs/diagrams), reports
tests/                 automated checks
results/               measurements, tables and figures
```

## 7. Scenarios

| Scenario | What it shows | Main result files |
|---|---|---|
| S1 | F1 load imbalance (initial loads 10 / 6 / 6 clients): one non-critical terminal is moved to another AP | `results/f1_s1.csv`, `results/pt_instructions_S1.csv` |
| S2 | F2 sensor technology choice (wide-area profile) | F2 page of the dashboard |
| S3 | F3 failure of AP-STOCK (6 clients lost) and recovery | `results/f3_s3.csv`, `results/pt_instructions_S3.csv` |
| S4 | F3 failure of the link to SRV-01 (no alternative path) | `results/f3_s4.csv` |
| S5 | F4 alarm during a video flow | `results/pt_instructions_S5.csv` |

Select the scenario in the dashboard sidebar to see it, or run `python kpi.py` to compute all of them with seed 42.

## 8. Parameters

All numeric parameters are in `config/params.yaml`: AP capacity, metric weights, load thresholds, RSSI floor, F2 rating scale and range limits, F3 probe period and number of failures, KPI targets. To change a threshold, edit the value there, then run `python -m pytest -q` and `python kpi.py` again. Do not copy a number into the code.

## 9. Limits

- Packet Tracer cannot simulate Zigbee, BLE or LoRaWAN. They remain logical gateway connections and per-sensor labels in the Python model.
- F2 only recommends a technology. It never reconfigures a radio.
- The signal strength (RSSI) values and the load figures are simulated; the data are fictional reference values.
- F3 uses 2 consecutive failed probes every 5 s (target 15 s). This differs on purpose from the 3 probes every 10 s of the reference diagram D8.
- This is a virtual simulation, not a deployment.

## 10. Authors

- **Yomna:** Python algorithms F1 to F4, Streamlit dashboard, KPI graphs, report parts 1 to 4 and 6.
- **Maram:** network architecture, Packet Tracer, scenarios, tests, KPI measurement, report parts 5 and 7.
