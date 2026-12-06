# final_pawvigate status

**When:** Friday Dec 4, 2026, ~12:06 AM America/New_York  
**Folder (NEW only):** `/home/pawvigate/Pawvigate_Tests/final_pawvigate/`  
**Demo 5:** untouched (md5 `80d3e714d38bb14121446b1f07094519`)  
**Motors tonight:** not enabled

## Files

| Path | Role |
| --- | --- |
| `/home/pawvigate/Pawvigate_Tests/final_pawvigate/README.md` | Dry-run vs live drive |
| `.../supervised_demo.py` | Integrated supervised controller |
| `.../sensors_lidar.py` | STL-19P custom parser (Demo 5 patterns) |
| `.../sensors_imu.py` | BNO055 + jump filter |
| `.../logs/` | Run JSONL + summaries |

## Behavior

- Short straight drive with IMU heading hold + jump rejection
- LiDAR forward/side stop + critical device / sensor-loss stop
- Optional `--bypass` Demo 5–style box-bypass plan
- **Default DRY-RUN** (live sensors, intended DPS logged, motors untouched)
- Live motors **only** with both `--enable-motors --i-am-watching`

## How to run

```bash
cd /home/pawvigate/Pawvigate_Tests/final_pawvigate
PY=/home/pawvigate/pawvigate-env/bin/python

# Dry-run (safe)
$PY supervised_demo.py --distance-cm 80 --dry-seconds 4
$PY supervised_demo.py --bypass --dry-seconds 2

# Live (supervised spotter required — NOT run yet)
$PY supervised_demo.py --enable-motors --i-am-watching --distance-cm 60 --stop-cm 36
```

## Dry-run smoke (just now)

| Run | Exit | Result |
| --- | --- | --- |
| Straight | **0 PASS** | `straight:DRY_FORWARD_COMPLETE`; FRONT≈80.9 cm; log `logs/supervised_20261204_000543*` |
| Bypass plan | **0 PASS** | all 8 steps `*_COMPLETE`; log `logs/supervised_20261204_000550*` |

Motor actions logged as `dps_dry` / `stop_dry` only.

## Next (when user is watching)

1. Clear short indoor/outdoor path  
2. Live straight with dual flags at low distance (e.g. 40–60 cm)  
3. Optionally live `--bypass` with cardboard  
4. Record video for demos  

Do not use live flags unattended.
