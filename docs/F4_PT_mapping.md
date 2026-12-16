# F4 Packet Tracer mapping for SW-CORE

The Packet Tracer device is SW-CORE, a Layer-3 switch; its interfaces use
`Gi1/0/x` names. Apply supported QoS configuration on the relevant switch
interfaces. The mappings below match traffic that has already been marked:

| Traffic | Class | DSCP |
|---|---|---|
| Security alarms | P0 | EF (46) |
| Machines and AGVs | P1 | AF41 (34) |
| Sensors and terminals | P2 | AF31 (26) |
| Cameras and updates | P3 | CS1 (8) |
| Servers and IoT gateways | P2 (default) | AF31 (26) |

If this Packet Tracer switch cannot apply a policy-map, these extended ACLs
match packets by their existing DSCP value:

```text
ip access-list extended F4-P0
 permit ip any any dscp ef
ip access-list extended F4-P1
 permit ip any any dscp af41
ip access-list extended F4-P2
 permit ip any any dscp af31
ip access-list extended F4-P3
 permit ip any any dscp cs1
```

ACL matching alone does not mark, prioritize, or shape traffic. Strict P0
priority capped at 10%, the P1/P2 weighted shares of 35%/30%, the P3 remainder
and 20% cap at load 0.80 or more, and the 600-second same-zone camera promotion
are **Python only** when the switch cannot apply the corresponding QoS policy.
For P3, "guaranteed 25" means the remainder in normal conditions, not a fixed
25% reservation; its 20% cap applies at load 0.80 or more.

The PDF example uses AF31 for supervision. This project uses AF41/P1 for
machines and AGVs, and AF31/P2 for sensors and terminals.

ACLs end in implicit deny; do not apply them as access-groups, and use only to count matches with `show access-lists`.
Apply on Gi1/0/6 (toward SRV-01) and test with a PDU that sets DSCP; if unsupported, S5 stays Python-only.
