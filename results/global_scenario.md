# Global scenario (seed 42)

## 1) New equipment and F2 technology recommendation
- Added NEW-ALARM-01 in production with criticality 5.
- F2 recommends 4G/5G (score 0.821), the highest scoring eligible technology. LoRaWAN écartée pour NEW-ALARM-01 : débit insuffisant.

## 2) F4 criticality classification
- NEW-ALARM-01: P0, DSCP EF (46), WMM AC_VO.

## 3) AP-PROD load increase (S1)
- F1 congestion alert: congestion; load 0.818.
- F1 reassignments:
  - PROD-TERM-01: AP-PROD -> AP-STOCK.

## 4) AP-STOCK failure and recovery (S3)
- F3 detects AP-STOCK (MTTD 10 s); impacted: STOCK-AGV-01, STOCK-AGV-02, STOCK-MACH-01, STOCK-MACH-02, STOCK-TERM-01, STOCK-CAM-01.
  - STOCK-AGV-01 -> AP-SUP (reconnexion proposée).
  - STOCK-AGV-02 -> AP-SUP (reconnexion proposée).
  - STOCK-MACH-01 -> AP-PROD (reconnexion proposée).
  - STOCK-MACH-02 -> AP-SUP (reconnexion proposée).
  - STOCK-TERM-01 -> AP-SUP (reconnexion proposée).
  - STOCK-CAM-01 -> AP-PROD (reconnexion proposée).
- F1 recomputes loads after simulated recovery: AP-PROD=0.825, AP-STOCK=0.000, AP-SUP=0.552.
- F1 status after recovery: {'AP-PROD': 'congestion', 'AP-STOCK': 'normal', 'AP-SUP': 'normal'}.

## 5) Saturated network (S5)
- F4 priority alarm delivery: 100.0%; served first within 100 ms: True.
- Priority P3 video loss: 68.9%; P0 loss: 0.0%; P1 loss: 0.0%.
- Video degraded first: True.
