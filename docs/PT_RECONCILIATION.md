| Item | Maram | Ours | Difference |
|---|---|---|---|
| Catalogue IDs | 50 IDs | 50 IDs | None |
| Catalogue rows differing in zone, AP, VLAN or type | None | None | None |
| AP-STOCK Wi-Fi clients | STOCK-MACH-01, STOCK-MACH-02, STOCK-AGV-01, STOCK-AGV-02, STOCK-CAM-01, STOCK-TERM-01 | STOCK-MACH-01, STOCK-MACH-02, STOCK-AGV-01, STOCK-AGV-02, STOCK-CAM-01, STOCK-TERM-01 | None |
| Topology links | 7 wired, 46 Wi-Fi | 7 wired, 46 Wi-Fi | None |
| Overload threshold | 8 clients | 8 clients | None |
| Probe period | 10 s in the D8 conflict; 15 s target | 5 s | 5 s shorter; selected policy is 2 probes x 5 s |
| Failures to declare | 3 in the D8 conflict | 2 | 1 fewer; selected policy meets the strict <15 s target |
| Maximum clients per AP | No Maram capacity value found in the requested sources | 10 (`clients_max_per_ap`) | Proposed ours value; Maram not specified |
| PROJECT_CONTEXT 8-client line | 8-client overload threshold; to be confirmed | 8 (`overload_clients_per_ap`) | Numeric agreement, but confirmation remains stated in context |
