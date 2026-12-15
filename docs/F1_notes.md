# F1 notes

F1 may recommend moving a non-critical camera or terminal to another AP when
the target RSSI and projected load meet the configured limits. This cross-AP
move changes the client to the target AP's SSID and VLAN and requests a new
DHCP address. It is a recommendation, not an applied network change.

To reproduce a proposed move in Packet Tracer, Maram should change that client's
SSID to the target AP's SSID and renew its DHCP address. Confirm the target
VLAN and address before recording the scenario result.

The D6 S1 figures are fictional reference values. The configured model starts
AP-PROD at 50.64% and reaches 81.75% after S1, rather than 55% and 88%. It
proposes one move, PROD-TERM-01 to AP-STOCK. The projected loads are AP-PROD
65.56% and AP-STOCK 47.01%, compared with D6's 68% and 55%. AP-PROD is within
the 5-point tolerance, but AP-STOCK is 7.99 points below it and the model moves
one client rather than three. The model uses the configured 45% client, 40%
throughput, 10% channel-use, and 5% retransmission weights. The terminal's
video flow is enough to bring AP-PROD below the congestion threshold after one
move, so further moves are not proposed.
