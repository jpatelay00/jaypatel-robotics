# final_pawvigate — supervised demo runs / videos

**NEW folder only.** Does not modify Demo 5 or `checkpoint3/` scripts.

## Modes

| Mode | Flags | Motors |
| --- | --- | --- |
| **Dry-run (default)** | none | Never touched. Live IMU + LiDAR polled; intended DPS logged. |
| **Live drive** | `--enable-motors --i-am-watching` | Short supervised motion. Spotter required. |

`--enable-motors` alone is refused. `--i-am-watching` alone stays dry-run.

## Setup

```bash
ssh pawvigate@10.0.0.245
cd /home/pawvigate/Pawvigate_Tests/final_pawvigate
PY=/home/pawvigate/pawvigate-env/bin/python
```

Confirm hub/sensors: `/dev/ttyUSB0` (LiDAR), BNO055 on I2C, clear floor space before any live run.

## Dry-run smoke (safe — do this first)

```bash
$PY supervised_demo.py --distance-cm 80 --dry-seconds 4
# optional bypass plan (still dry):
$PY supervised_demo.py --bypass --dry-seconds 2
```

Logs: `logs/supervised_*.jsonl` + `*_summary.json`

## Live drive (supervised only)

Clear a short path. One person watching the robot. Ctrl-C / power if needed.

```bash
$PY supervised_demo.py --enable-motors --i-am-watching --distance-cm 60 --stop-cm 36
# optional Demo5-style bypass sequence:
$PY supervised_demo.py --enable-motors --i-am-watching --bypass --stop-cm 36
```

Physical forward = bottom-camera side (negative DPS). LiDAR front ≈ 270°.

## Files

| File | Role |
| --- | --- |
| `supervised_demo.py` | Integrated controller |
| `sensors_lidar.py` | STL-19P custom parser |
| `sensors_imu.py` | BNO055 + jump filter |
| `README.md` | This file |
| `logs/` | Run artifacts |

## Safety

Stops (dry or live) on: forward obstacle ≤ stop-cm, side too close, LiDAR stale/missing, critical device missing (`/dev/ttyUSB0`, `/dev/video0`, `/dev/video1`), IMU unavailable / large heading error (live).
