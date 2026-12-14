# Topology and addressing changes

| Item | Before | After | Source |
|---|---|---|---|
| Source authority | Diagram-first for the whole network | Maram's 14 Dec 2026 plan governs topology/addressing; diagrams govern geometry and policy flowcharts; roadmap follows | User-provided source priority |
| AP identity and SSIDs | AP1/AP2/AP3 shared `USINE-WIFI` | AP-PROD / INDUSTRIE-PROD, AP-STOCK / INDUSTRIE-STOCK, AP-SUP / INDUSTRIE-SUP | Maram's plan; name mapping in project context |
| AP channels, VLANs, and initial load | Channels 1/6/11; shared VLAN/SSID plan; no initial client counts | 1/10/10 clients, 6/20/6 clients, 11/30/6 clients respectively | Maram's plan |
| IoT gateways | GW-IOT1/GW-IOT2 as logical gateways | GW-IOT-1 / IOT-GW1 / channel 3 / 12 production sensors; GW-IOT-2 / IOT-GW2 / channel 9 / 8 stockage + 4 supervision sensors; both VLAN 40 and no IP | Maram's plan |
| Wi-Fi security and device models | Not specified in shared files | WPA2-PSK with AES; APs and gateways are Access Point-PT with no IP; key omitted | Maram's plan |
| Wired topology | R1, SW1, two servers | SW-CORE Layer 3 switch for inter-VLAN routing/DHCP; prior D3 topology marked superseded and to validate | Maram's plan; D3 conflict recorded |
| Server names and connections | SRV-SUPERV / SRV-DATA, host octets only | SRV-01 monitoring at 192.168.30.10 on Gi1/0/6 VLAN 30; SRV-02 data at 192.168.30.11 on Gi1/0/7 VLAN 30 | Maram's plan |
| VLAN plan | VLAN 10 WIFI_USINE, 20 IOT, 30 SUPERVISION | VLAN 10 PRODUCTION, 20 STOCKAGE, 30 SUPERVISION, 40 IOT, 99 ADMIN; /24 subnets, .1 gateways, DHCP .21-.254, .1-.20 excluded, DNS 192.168.30.10; ADMIN has no DHCP | Maram's plan |
| Switch port table | Router-switch trunk and D3's older access ports | Gi1/0/1-7 assigned to the three APs, two gateways, and two servers on the specified VLANs | Maram's plan |
| Device allocation | Assumed per-zone type distribution | By sensors/machines/AGVs/cameras/terminals: production 12/4/2/2/2; stockage 8/2/2/1/1; supervision 4/0/0/1/5, plus 2 servers and 2 gateways | Maram's equipment matrix |
| Client load and F1 | No client-count overload input | AP client totals 10/6/6; overload at 8 clients; proposed maximum 10 clients per AP | Maram's plan; maximum is proposed and flagged |
| Naming and mobility | Generic type prefixes; no mobile ID list | Zone-based names and four specified AGV IDs added | Maram's plan |
| Sensor connectivity | Logical gateway attachment; VLAN 20 | Wi-Fi to GW-IOT-1/2 in Packet Tracer; sensor technologies remain labels; IoT VLAN 40 | Maram's plan |
| Scenario mapping | S1 used the 55%-to-88% D6 trigger; S3 named AP2 | S1 starts at 10/6/6 and maps to Maram's S2; D6 trigger retained as a commented alternative; S3 shuts Gi1/0/2, losing 6 AP-STOCK clients | Maram's plan and D6; mapping per task |
| F3 timing | 3 failures at 10 s; 30 s target | Selected alternative: 2 failures at 5 s; 10 s detection against a 15 s target; D8 difference is explicitly marked | Maram's <15 s requirement and user-selected alternative; D8 conflict |
| S4 detail | Server-link failure without a specific link | Gi1/0/6 to SRV-01 is only a proposal, pending confirmation | Existing scenario; confirmation requested |
| Retained decision-engine behavior | MAPE-K and F1-F4 rules from diagrams | Preserved; monitoring remains on its 10 s cycle, separate from F3 probes | D1, D5, D6, D8 |

## Open points

1. Channels 3 and 9 of the IoT gateways overlap with the AP channels 1, 6 and 11 in a real 2.4 GHz deployment: ask Maram whether it is intentional.
2. S1 definition conflict (see `config/params.yaml`).
3. S4: which link is cut.
4. `clients_max_per_ap = 10` is derived from the 8-client threshold.
5. D3 shows R1 + SW1 + ACL; Maram's model has only SW-CORE (no ACL mentioned).
6. Probe period: requested 4 s × 3 probes; selected alternative is 2 × 5 s, while D8 specifies 10 s × 3.
7. `equipements_usine.csv` has not been received yet; compare it with `data/catalogue.csv` once it arrives.
8. The overload threshold of 8 clients is marked "to confirm" in Maram's document.
