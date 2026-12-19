# F3 recovery notes

The six Wi-Fi clients in the stockage zone are 52-65 m from AP-PROD, outside
its 35 m coverage radius in D2. Their simulated RSSI only marginally passes
the -75 dBm alternative-AP rule; this threshold pass should not be read as
assured real-world coverage.

Among valid APs, F3 chooses the strongest RSSI and breaks ties by lower
projected load. The overload marker is set above 12 clients; the configured
Packet Tracer AP capacity is 15 clients, and the marker does not reject a move.

In the seeded S3 run, F3 proposes AP-SUP for STOCK-AGV-01, STOCK-AGV-02,
STOCK-MACH-02, and STOCK-TERM-01; it proposes AP-PROD for STOCK-MACH-01 and
STOCK-CAM-01. The resulting client totals are AP-PROD 12, AP-STOCK 0, and
AP-SUP 10. This differs from Maram's all-AP-SUP plan (12/15): F3 ranks each
client's valid candidates by RSSI and cumulative weighted load, and does not
enforce the Packet Tracer 15-client cap as a refusal rule. For example,
STOCK-MACH-01 has stronger simulated RSSI at AP-PROD (-71.7 dBm) than AP-SUP
(-73.5 dBm), while AP-SUP is the only valid candidate for STOCK-TERM-01.
Maram's plan would refuse AP-PROD for all six clients because 10 + 6 exceeds
15. The main S3 plan to show is the F3 split above, marked «à confirmer avec Maram
et l'encadrant». The separate `pt_instructions_S3_variante_maram.csv` documents
Maram's all-six-to-AP-SUP plan (12 of 15); it is a comparison variant, not a
change to F3's rules or its generated primary instructions.

## S3 – Comparaison avec Packet Tracer
- Éléments touchés : identiques (les 6 clients Wi-Fi du stockage, aucun capteur).
- Plan de reprise : Python répartit 4 clients vers AP-SUP et 2 vers AP-PROD (meilleur RSSI, charge cumulée), soit 10 et 12 clients ; Maram reconnecte les 6 vers AP-SUP (12 sur 15). Les deux respectent la limite de 15. Plan Python à confirmer avec Maram et l'encadrant ; celui de Maram est la variante (pt_instructions_S3_variante_maram.csv).
- Délais : MTTD 10 s, MTTR 25 s (15 s de reconnexion supposées), identiques au tableau de bord et à `kpi_table.csv` ; l'objectif de détection de 15 s est atteint ; coupure mesurée dans Packet Tracer : <à compléter>.
- Deux sondes toutes les 5 s détectent plus vite mais risquent davantage de fausses alarmes ; la divergence avec D8 (3 sondes toutes les 10 s) est volontaire, à valider avec l'encadrant.
- S4 : non récupérable sans lien secondaire ; 49 équipements touchés pour SRV-01. Pas de fichier Packet Tracer pour S4 : <à compléter>.
- Limites : le partage 4+2 dépend du bruit de la graine 42 ; l'objectif de détection de 15 s n'est pas atteint avec 3 sondes toutes les 10 s (30 s), décision à valider.
