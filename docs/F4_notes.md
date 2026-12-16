# F4 S5 notes

The F4 S5 simulation models one AP uplink at 20 Mbps. Four camera streams
averaging 5 Mbps each contribute 20 Mbps before machine, AGV, sensor, terminal,
or update traffic, so this is a deliberate bottleneck assumption. It is
separate from the existing 90 Mbps general simulation capacity.

The model uses a 64-packet queue, 1200-byte data packets, 128-byte alarm
packets, and an assumed 0.1 Mbps update stream. Camera rates are drawn from
2-8 Mbps with the supplied random seed; other device rates use their configured
profile minima. In S5 the alarm is in stockage, so STOCK-CAM-01 is promoted to
P1 for 600 seconds.

Maram's `usine_S_trafic.pkt` shows only ICMP events; no traffic priority is
applied in Packet Tracer. The Python simulation supplies the F4 priority
comparison and per-class delivery, delay, and loss metrics.
