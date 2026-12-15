# F2 scoring and range notes

## Range limits

| Technology | Maximum range | Basis |
|---|---:|---|
| Wi-Fi | 35 m | D2 AP1/AP2 radius; [Wi-Fi fiche](./fiches/wifi.md) describes tens of metres indoors. |
| BLE | 30 m | Project assumption for standard PHY. [BLE fiche](./fiches/ble.md) says range varies by PHY and gives no standard-PHY maximum. |
| Zigbee without relays | 50 m | Project assumption for a direct hop. [Zigbee fiche](./fiches/zigbee.md) describes normal-home coverage but gives no distance. |
| LoRaWAN | 15,000 m | [LoRaWAN fiche](./fiches/lorawan.md) L1: up to 15 km in rural areas. |
| 4G/5G | 10,000 m | Project assumption for a modelled cell. [Cellular fiche](./fiches/4g-5g.md) says coverage depends on deployment. |

The configured metre filter is strict: a requested range greater than the
technology limit eliminates that technology. A Zigbee technology eliminated
only by range is offered as “Zigbee avec routeurs relais.”

## Importance rules

- Battery power gives energy importance 5; sector power gives the minimum.
- Criticality at or above the configured threshold gives latency and reliability
  importance 5.
- Mobility need is 1 for fixed, 3 for mobile, and 5 for very mobile equipment.
- Mobility importance is 2 for fixed, 3 for mobile, and 5 for very mobile
  equipment. Fixed equipment retains a low, nonzero weight to match D7's
  example vector; this is why its importance is 2 rather than 1.
- A tolerated latency above the D9 100 ms target and a 300 s or longer message
  interval each give their criterion importance 1.
- Low-criticality reliability defaults to 3. Range and throughput importance
  follow their normalized profile needs.

For the D7 profile, the importance vector in criterion order is
`[5, 1, 5, 2, 1, 1, 3]`. For LoRaWAN this gives
`(25 + 1 + 25 + 4 + 1 + 1 + 9) / (5 * 18) = 66 / 90 = 0.733`.

## PDF C.2 reference profiles

The eight reference inputs are in `config/params.yaml`. Numeric points used
for qualitative values such as “moderate” or “continuous” are explicitly
marked as assumptions there; the PDF ranges and criticality labels are kept.
No importance weights were changed to obtain agreement.
Elimination follows D7 for range, throughput, latency, mobility, and cadence.

The tested outcomes agree with C.2: the ordinary sensor selects Zigbee; the
20 m short-distance variant selects BLE, and the D7 S2 wide-area profile
(120 m, 300 s) selects LoRaWAN; the machine
selects Wi-Fi as its radio fallback with wired-first recommended; the AGV,
camera, and terminal select Wi-Fi; the alarm recommends wired-first with
4G/5G among its radio paths; the server recommends wired-first; and the
external link selects 4G/5G. The server's gigabit Ethernet rate is not scored
as a radio technology; `filaire_recommande` represents the wired-first choice.

The sensitivity script perturbs each importance by one point where that
change stays in the configured 1-5 scale, then reranks technologies that pass
the elimination filters. None of these perturbations changes the top choice
for the current profiles, so the switch CSV contains only its header.

According to `results/f2_sensitivity_summary.csv`, seven of the eight profiles
leave a single eligible technology after filtering, so importance changes
cannot alter their result. Only the alarm profile has competition, with three
eligible technologies; its top-two margin is 0.063158 and it records zero
switches across ten tested cases, so the result is stable.
