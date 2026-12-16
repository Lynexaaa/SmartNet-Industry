# F3 recovery notes

The six Wi-Fi clients in the stockage zone are 52-65 m from AP-PROD, outside
its 35 m coverage radius in D2. Their simulated RSSI only marginally passes
the -75 dBm alternative-AP rule; this threshold pass should not be read as
assured real-world coverage.

Among valid APs, F3 chooses the strongest RSSI and breaks ties by lower
projected load. The overload marker is set above 12 clients; the configured
Packet Tracer AP capacity is 15 clients, and the marker does not reject a move.
