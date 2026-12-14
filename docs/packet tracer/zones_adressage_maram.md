# Plan des zones et plan d'adressage

Projet Adaptive Wireless Network for Smart Industry, partie Packet Tracer.
Document destiné à la partie Python. Version du 14 décembre 2026.
Auteure : Maram.

> **Statut : source de référence** pour la topologie et l'adressage. `params.yaml`, `topologie.json` et les prompts des tâches sont alignés sur ce document.

---

## 1. Plan des zones

| Zone | Point d'accès Wi-Fi | SSID | Canal | VLAN | Équipements |
|---|---|---|---|---|---|
| Production | AP-PROD | INDUSTRIE-PROD | 1 | 10 | 22 |
| Stockage | AP-STOCK | INDUSTRIE-STOCK | 6 | 20 | 14 |
| Supervision | AP-SUP | INDUSTRIE-SUP | 11 | 30 | 14 |

Total : 50 équipements, hors 3 points d'accès et le switch.

### Répartition des équipements par zone

| Équipement | Production | Stockage | Supervision | Total |
|---|---|---|---|---|
| Capteurs IoT | 12 | 8 | 4 | 24 |
| Machines industrielles | 4 | 2 | 0 | 6 |
| Robots mobiles (AGV) | 2 | 2 | 0 | 4 |
| Caméras | 2 | 1 | 1 | 4 |
| Terminaux | 2 | 1 | 5 | 8 |
| Serveurs | 0 | 0 | 2 | 2 |
| Passerelles IoT | 0 | 0 | 2 | 2 |
| **Total** | **22** | **14** | **14** | **50** |

### Charge de chaque point d'accès (état initial)

| Point d'accès | Clients Wi-Fi | Détail |
|---|---|---|
| AP-PROD | 10 | 4 machines, 2 AGV, 2 caméras, 2 terminaux |
| AP-STOCK | 6 | 2 machines, 2 AGV, 1 caméra, 1 terminal |
| AP-SUP | 6 | 1 caméra, 5 terminaux |

### Passerelles IoT et capteurs

| Passerelle | SSID | Canal | Capteurs rattachés |
|---|---|---|---|
| GW-IOT-1 | IOT-GW1 | 3 | 12 capteurs de production (PROD-SENS-01 à 12) |
| GW-IOT-2 | IOT-GW2 | 9 | 8 capteurs de stockage et 4 de supervision (STOCK-SENS-01 à 08, SUP-SENS-01 à 04) |

Les technologies Zigbee, BLE et LoRaWAN ne sont pas simulées dans Packet Tracer. Tous les capteurs sont connectés en Wi-Fi à leur passerelle. La technologie réelle de chaque capteur est une étiquette fournie dans le fichier `equipements_usine.csv`.

---

## 2. Plan d'adressage IP et VLAN

| VLAN | Nom | Sous-réseau | Passerelle | Plage DHCP | Contenu |
|---|---|---|---|---|---|
| 10 | PRODUCTION | 192.168.10.0/24 | 192.168.10.1 | .21 à .254 | Clients Wi-Fi de AP-PROD |
| 20 | STOCKAGE | 192.168.20.0/24 | 192.168.20.1 | .21 à .254 | Clients Wi-Fi de AP-STOCK |
| 30 | SUPERVISION | 192.168.30.0/24 | 192.168.30.1 | .21 à .254 | Clients Wi-Fi de AP-SUP et serveurs |
| 40 | IOT | 192.168.40.0/24 | 192.168.40.1 | .21 à .254 | Capteurs IoT |
| 99 | ADMIN | 192.168.99.0/24 | 192.168.99.1 | non utilisé | Administration, interface inactive |

Les adresses .1 à .20 de chaque réseau sont exclues du DHCP (réservées à l'infrastructure). Le serveur DNS annoncé par DHCP est `192.168.30.10`.

### Adresses fixes

| Équipement | Adresse | Masque | Passerelle |
|---|---|---|---|
| SW-CORE (interface VLAN 10) | 192.168.10.1 | 255.255.255.0 | |
| SW-CORE (interface VLAN 20) | 192.168.20.1 | 255.255.255.0 | |
| SW-CORE (interface VLAN 30) | 192.168.30.1 | 255.255.255.0 | |
| SW-CORE (interface VLAN 40) | 192.168.40.1 | 255.255.255.0 | |
| SW-CORE (interface VLAN 99) | 192.168.99.1 | 255.255.255.0 | |
| SRV-01 (monitoring) | 192.168.30.10 | 255.255.255.0 | 192.168.30.1 |
| SRV-02 (données) | 192.168.30.11 | 255.255.255.0 | 192.168.30.1 |

Tous les autres équipements reçoivent leur adresse par DHCP. Les points d'accès et les passerelles IoT sont des Access Point-PT : ils ne demandent pas d'adresse IP.

---

## 3. Câblage du switch SW-CORE

Le switch est un modèle dont les ports s'appellent `GigabitEthernet1/0/x`. Tous les câbles sont de type cuivre droit (Copper Straight-Through).

| Port | Équipement | Port de l'équipement | VLAN |
|---|---|---|---|
| Gi1/0/1 | AP-PROD | Port 0 | 10 |
| Gi1/0/2 | AP-STOCK | Port 0 | 20 |
| Gi1/0/3 | AP-SUP | Port 0 | 30 |
| Gi1/0/4 | GW-IOT-1 | Port 0 | 40 |
| Gi1/0/5 | GW-IOT-2 | Port 0 | 40 |
| Gi1/0/6 | SRV-01 | FastEthernet0 | 30 |
| Gi1/0/7 | SRV-02 | FastEthernet0 | 30 |

Le VLAN d'un SSID est imposé par le port du switch où est branché l'AP.

---

## 4. Modèles utilisés dans Packet Tracer

| Rôle | Modèle |
|---|---|
| Switch central | Switch de niveau 3 (routage inter-VLAN et DHCP) |
| Points d'accès et passerelles IoT | Access Point-PT |
| Machines, caméras, terminaux | Laptop-PT avec module Wi-Fi (PT-LAPTOP-NM-1W) |
| Robots AGV | Tablet PC-PT |
| Capteurs | Things IoT (Temperature Monitor, Motion Detector, Smoke Detector) |
| Serveurs | Server-PT |

Sécurité Wi-Fi : WPA2-PSK avec chiffrement AES. Clé utilisée dans la maquette : `Industrie@2026`.

---

## 5. Convention de nommage

| Type | Format | Exemple |
|---|---|---|
| Machine industrielle | ZONE-MACH-nn | PROD-MACH-01 |
| Robot AGV | ZONE-AGV-nn | STOCK-AGV-02 |
| Caméra | ZONE-CAM-nn | SUP-CAM-01 |
| Terminal | ZONE-TERM-nn | SUP-TERM-05 |
| Capteur | ZONE-SENS-nn | STOCK-SENS-08 |
| Serveur | SRV-nn | SRV-01 |
| Passerelle IoT | GW-IOT-n | GW-IOT-2 |
| Point d'accès | AP-ZONE | AP-STOCK |

`ZONE` vaut `PROD`, `STOCK` ou `SUP`.

---

## 6. Paramètres utiles pour le moteur Python

| Paramètre | Valeur proposée | Remarque |
|---|---|---|
| Nombre d'AP Wi-Fi | 3 | AP-PROD, AP-STOCK, AP-SUP |
| Charge initiale | 10 / 6 / 6 clients | Déséquilibre de départ, utile pour le scénario S2 |
| Seuil de surcharge | 8 clients par AP | À confirmer côté Python |
| Panne simulée (S3) | Arrêt du port Gi1/0/2 | Coupe AP-STOCK et ses 6 clients |
| Équipements mobiles | PROD-AGV-01, 02 et STOCK-AGV-01, 02 | Mobilité : oui |
| Délai de détection d'une panne | moins de 15 secondes | Exigence du cahier des charges |

Le fichier `equipements_usine.csv` contient une ligne par équipement avec sa zone, sa technologie, son rattachement, son VLAN, son adresse, la distance estimée, le débit, la mobilité et la priorité du trafic. Les adresses DHCP réellement attribuées peuvent être relevées avec la commande `show ip dhcp binding` sur SW-CORE.
