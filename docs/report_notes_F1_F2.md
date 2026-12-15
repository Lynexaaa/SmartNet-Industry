# Report notes: F1 and F2

## F1 — Load balancing

- Method: calculate a normalized load for each AP, then identify congestion.
- Formula: `L = Σ(weight_i × normalized_metric_i) / Σ(weight_i)`.
- Parameters: client capacity, metric weights, thresholds, RSSI floor, and transfer target come from `params.yaml`.
- S1 result: the recommendation moves a production terminal to AP-STOCK.
- AP-PROD load: `0.8175` before and `0.6556` after, from `results/f1_s1.csv`.
- AP-STOCK load: `0.3082` before and `0.4701` after, from `results/f1_s1.csv`.
- AP-SUP load: `0.3410` before and after, from `results/f1_s1.csv`.
- Maximum load: `0.8175` before and `0.6556` after; standard deviation falls from `0.2327` to `0.1291`.
- Jain index rises from `0.8152` to `0.9348`; the results CSV records one proposed move.
- Limit: these are simulated metrics; recommendations do not reconfigure a physical network.

## F2 — Technology choice

- Method: filter technologies against profile needs, then rank those that remain.
- Formula: `score = Σ(importance_i × note_i) / (maximum_note × Σ importance_i)`.
- Parameters: rating scale, range limits, elimination threshold, and importance rules are read from `params.yaml`.
- Needs come from the equipment profile, including range, throughput, latency, cadence, and mobility.
- Importance reflects the profile's power source, criticality, mobility, and reporting interval.
- The external-connectivity requirement controls whether cellular technology remains eligible.
- `results/f2_sensitivity.csv` records no top-choice changes for the generated sensitivity cases.
- This result describes the sensitivity run; it is not an agreement score against the reference table.
- The sensitivity output has no per-profile ranking rows or score comparisons to report.
- Limit: F2 recommends a technology; it does not configure a radio or prove field performance.
