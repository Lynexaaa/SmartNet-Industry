# Catalogue assumptions

- Six of the 24 sensors are modeled as alarm-capable; these six have criticality
  5, while the other sensors have criticality 2. This is a project assumption,
  not a count shown in D2. The selected IDs are PROD-SENS-01 through
  PROD-SENS-06.
- Per-zone device types and positions follow the symbols in diagram D2. Symbol
  centers were mapped proportionally into the factory's 120 m x 80 m coordinate
  frame and are fixed, not random. Ten Wi-Fi positions were adjusted to keep
  their own-AP RSSI usable or to provide F1 candidates in the AP-PROD/AP-STOCK
  overlap: PROD-MACH-02, PROD-AGV-01, PROD-AGV-02, PROD-CAM-01,
  PROD-CAM-02, PROD-TERM-01, STOCK-MACH-01, SUP-CAM-01, SUP-TERM-01, and
  SUP-TERM-05. PROD-CAM-01, PROD-CAM-02, and PROD-TERM-01 are the three
  production cameras/terminals placed in the overlap. Zones and AP assignments
  remain unchanged.
- The two logical gateways and both servers are placed in supervision. Sensors
  in production attach to GW-IOT-1; stockage and supervision sensors attach to
  GW-IOT-2. This models gateway attachment, not physical radio coverage.
- The configured seed controls only sampled profile attributes such as rates
  and latency. Coordinates come from the D2 symbol layout and the placement
  adjustments described above.
- Sensor rates are sampled from 0.1 to 0.99 kbps to honor the under-1-kbps
  requirement. Machine and AGV latency samples use integer millisecond values
  below their respective limits.
- Fields without a specified numeric range (for example sensor latency,
  camera latency, and terminal reporting interval) are left blank in the CSV
  rather than presented as measured values.
- Fixed infrastructure and cameras use secteur power; sensors, AGVs, and
  technician terminals use pile power. Servers are assigned criticality 5 and
  gateways criticality 4 because their criticality is not specified in the
  project parameters.
