# Scénarios de test

Chaque scénario part de `pkt/usine_v2_complete.pkt`. Les résultats ci-dessous viennent des captures du dossier `captures/`. Les cases « à compléter » n'ont pas encore de capture.

## État normal (S1 du CDC)

| Mesure | Résultat | Capture |
|---|---|---|
| Topologie : 3 zones, 24 capteurs, 2 serveurs | Complète | `captures/topologie/` |
| Ping inter-VLAN (production ou stockage vers SRV-01) | Réponses, TTL=127, moyenne de 7 à 21 ms. Premier paquet perdu (ARP) | `S1_01` à `S1_03` |
| Ping même VLAN (SUP-TERM-01 vers SRV-01) | 0 % de perte, moyenne 13 ms, TTL=128 | `S1_04` |

TTL=127 contre TTL=128 : le paquet inter-VLAN traverse bien le routage du switch.

## Surcharge d'AP-PROD (`usine_S_surcharge.pkt`)

- Changement : des clients du stockage passent sur le SSID `INDUSTRIE-PROD`.
- Attendu : AP-PROD au-dessus de 12 clients (13 avec 3 clients déplacés).
- À compléter : tableau équipement, AP, adresse, et capture de `show ip dhcp binding`.

## Panne d'AP-STOCK (`usine_S_panne_AP.pkt`)

- Changement : `interface gi1/0/2` puis `shutdown`. Les 6 clients du stockage sont touchés (STOCK-MACH-01 et 02, STOCK-AGV-01 et 02, STOCK-CAM-01, STOCK-TERM-01).
- Reprise : reconnexion vers AP-SUP (6 + 6 = 12 clients, sous la limite de 15). AP-PROD serait refusé (10 + 6 = 16).
- À compléter : ping avant, pendant et après, et durée de la coupure.

## Trafic mixte (`usine_S_trafic.pkt`)

- Changement : mode Simulation, filtre ICMP, un ping de PROD-CAM-01 et un ping de PROD-MACH-01 vers 192.168.30.10.
- Attendu : aucune QoS configurée dans la maquette, donc pas de priorité. La priorisation est calculée par le moteur Python à partir de la colonne `criticite`.
- À compléter : capture de la liste des événements.

## Coupure de couverture (`usine_S_degradation.pkt`)

- Changement : portée d'AP-PROD réduite dans Config > Port 1.
- Résultat observé sur PROD-MACH-01 : avant, 4 paquets sur 4 reçus (9 à 36 ms, moyenne 19 ms). Pendant la coupure, 4 paquets envoyés, 0 reçu, 100 % de perte. Capture : `S5_01`.
- Limite : Packet Tracer ne simule pas une dégradation progressive. La latence et les pertes progressives sont à modéliser côté Python.
- À compléter : ping après rétablissement, et nombre d'appareils coupés.

## Tableau des KPI (à compléter)

| KPI | Avant | Après |
|---|---|---|
| Clients par AP | 10 / 6 / 6 | à compléter (surcharge) |
| Équipements connectés | 50 sur 50 | à compléter (panne) |
| Latence en ping inter-VLAN | 7 à 36 ms | à compléter |
| Perte de paquets | 0 % | 100 % pendant la coupure |
| Temps de détection d'une panne | | calculé par le moteur Python |
| Alarmes critiques détectées | | calculé par le moteur Python |
