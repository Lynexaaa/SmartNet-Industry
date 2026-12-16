# Maquette Packet Tracer : usine intelligente (50 équipements)

Partie réseau du projet Adaptive Wireless Network for Smart Industry.
Ce dossier contient la maquette, ses données et les résultats des scénarios.

## Contenu

| Dossier / fichier | Contenu |
|---|---|
| `pkt/usine_v2_complete.pkt` | État normal : 10 / 6 / 6 clients Wi-Fi, 24 capteurs, 2 serveurs. **Base, ne pas modifier** |
| `pkt/usine_S_surcharge.pkt` | Surcharge d'AP-PROD (clients du stockage déplacés) |
| `pkt/usine_S_panne_AP.pkt` | Panne d'AP-STOCK (`shutdown` sur gi1/0/2) puis reconnexion |
| `pkt/usine_S_trafic.pkt` | Trafic mixte en mode Simulation |
| `pkt/usine_S_degradation.pkt` | Coupure de couverture d'AP-PROD, ping continu |
| `data/catalogue_corrige.csv` | Catalogue de l'équipe Python + colonnes ssid, port_switch, ip, modele_pt |
| `data/connexions_et_infrastructure.csv` | 53 liaisons (7 câbles, 46 Wi-Fi), ports Gi1/0/x |
| `config/config_SW-CORE.txt` | Configuration à coller dans le CLI du switch |
| `plan_zones_adressage.md` | Zones, VLAN, adressage, câblage, valeurs communes |
| `scenarios.md` | Pour chaque scénario : changement, résultat observé, données à transmettre |
| `captures/` | Captures d'écran rangées par scénario |

## Ouvrir la maquette

1. Ouvrir un fichier `.pkt` avec Cisco Packet Tracer (compte NetAcad gratuit).
2. Toujours repartir de `usine_v2_complete.pkt`, puis *Enregistrer sous* avant de tester un scénario.

## Valeurs communes (Packet Tracer et Python)

| Élément | Valeur |
|---|---|
| Capacité d'un AP | 15 clients |
| Seuil de surcharge | plus de 12 clients (80 %) |
| État normal | AP-PROD 10, AP-STOCK 6, AP-SUP 6 |
| AP de secours | AP-SUP |
| Serveur cible des tests | SRV-01, 192.168.30.10 |

## Ajouter ce dossier au dépôt GitHub

Copier le dossier `maquette_packet_tracer` à la racine du dépôt cloné, **sans toucher au dossier `data/` existant**, puis :

```
git pull
git add maquette_packet_tracer
git commit -m "Ajout maquette Packet Tracer, donnees et captures"
git push
```
