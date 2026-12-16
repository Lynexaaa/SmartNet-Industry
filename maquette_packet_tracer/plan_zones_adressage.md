# Plan des zones et plan d'adressage

## Zones

| Zone | Point d'accès | SSID | Canal | VLAN | Équipements |
|---|---|---|---|---|---|
| Production | AP-PROD | INDUSTRIE-PROD | 1 | 10 | 22 |
| Stockage | AP-STOCK | INDUSTRIE-STOCK | 6 | 20 | 14 |
| Supervision | AP-SUP | INDUSTRIE-SUP | 11 | 30 | 14 |

| Passerelle IoT | SSID | Canal | Capteurs |
|---|---|---|---|
| GW-IOT-1 | IOT-GW1 | 3 | 12 capteurs de production |
| GW-IOT-2 | IOT-GW2 | 9 | 8 de stockage et 4 de supervision |

Clés Wi-Fi : WPA2-PSK, AES, mot de passe de la maquette `Industrie@2026`.

## Répartition

| Équipement | Production | Stockage | Supervision | Total |
|---|---|---|---|---|
| Capteurs IoT | 12 | 8 | 4 | 24 |
| Machines | 4 | 2 | 0 | 6 |
| AGV | 2 | 2 | 0 | 4 |
| Caméras | 2 | 1 | 1 | 4 |
| Terminaux | 2 | 1 | 5 | 8 |
| Serveurs | 0 | 0 | 2 | 2 |
| Passerelles IoT | 0 | 0 | 2 | 2 |
| Total | 22 | 14 | 14 | 50 |

## VLAN et adressage

| VLAN | Nom | Sous-réseau | Passerelle | DHCP |
|---|---|---|---|---|
| 10 | PRODUCTION | 192.168.10.0/24 | 192.168.10.1 | .21 à .254 |
| 20 | STOCKAGE | 192.168.20.0/24 | 192.168.20.1 | .21 à .254 |
| 30 | SUPERVISION | 192.168.30.0/24 | 192.168.30.1 | .21 à .254 |
| 40 | IOT | 192.168.40.0/24 | 192.168.40.1 | .21 à .254 |
| 99 | ADMIN | 192.168.99.0/24 | 192.168.99.1 | inutilisé |

Adresses fixes : SRV-01 192.168.30.10, SRV-02 192.168.30.11. DNS annoncé par DHCP : 192.168.30.10.

## Câblage du switch SW-CORE (ports GigabitEthernet1/0/x)

| Port | Équipement | Port distant | VLAN |
|---|---|---|---|
| Gi1/0/1 | AP-PROD | Port 0 | 10 |
| Gi1/0/2 | AP-STOCK | Port 0 | 20 |
| Gi1/0/3 | AP-SUP | Port 0 | 30 |
| Gi1/0/4 | GW-IOT-1 | Port 0 | 40 |
| Gi1/0/5 | GW-IOT-2 | Port 0 | 40 |
| Gi1/0/6 | SRV-01 | FastEthernet0 | 30 |
| Gi1/0/7 | SRV-02 | FastEthernet0 | 30 |

## Simplifications de la maquette

- Zigbee, BLE et LoRaWAN ne sont pas simulés : les capteurs sont des Things IoT connectés en Wi-Fi à leur passerelle.
- Il n'y a pas de routeur : le switch de niveau 3 fait le routage entre VLAN et le DHCP.
- Les clients Wi-Fi sont des Laptop-PT (module PT-LAPTOP-NM-1W) et des Tablet PC-PT (AGV).
- Dans Packet Tracer, la portée Wi-Fi est « tout ou rien » : pas de dégradation progressive avec la distance.
- Les passerelles IoT ont été rapprochées de leurs capteurs dans la maquette, alors que le catalogue les place en zone de supervision.
