# F1 notes

F1 may recommend moving a non-critical camera or terminal to another AP when
the target RSSI and projected load meet the configured limits. This cross-AP
move changes the client to the target AP's SSID and VLAN and requests a new
DHCP address. It is a recommendation, not an applied network change.

To reproduce a proposed move in Packet Tracer, Maram should change that client's
SSID to the target AP's SSID and renew its DHCP address. Confirm the target
VLAN and address before recording the scenario result.
