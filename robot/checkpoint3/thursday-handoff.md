# Pawvigate Thursday-night handoff (Checkpoint 3)

**For:** Friday integration teammate  
**Written:** Thursday Dec 3, 2026, ~11:42 PM America/New_York  
**Updated:** Friday Dec 4, 2026, ~12:12 AM America/New_York (`final_pawvigate` + first live abort)  
**Pi:** `pawvigate@10.0.0.245` (password in team notes / `internal/pi-access.md`)  
**Deadline:** Sunday Dec 7, 2026 — controlled outdoor sidewalk demos

## Hard rules (unchanged)

- **Do not modify, overwrite, rename, or delete** any existing scripts under `/home/pawvigate/Pawvigate_Tests/` (especially **`demo5_obstacle_course.py`**).
- Wed–Thu sensor work: **NEW files only** under `/home/pawvigate/Pawvigate_Tests/checkpoint3/`.
- Supervised demo stack: **NEW files only** under `/home/pawvigate/Pawvigate_Tests/final_pawvigate/`.
- Do **not** use an RPLIDAR library for the STL-19P — custom 47-byte parser only.
- Preserve BNO055 ~112° jump rejection (copied into new IMU/collector code; Demo 5 unchanged).

**Integrity check:** `demo5_obstacle_course.py` still dated Nov 15; md5 `80d3e714d38bb14121446b1f07094519` as of this handoff.

---

## What works tonight

### Hardware (live on Pi after hub reconnect ~11:37 PM)

| Sensor | Device | Status |
| --- | --- | --- |
| LiDAR STL-19P | CP2102 → `/dev/ttyUSB0` @ 230400 | PASS (valid packets) |
| GPS | u-blox 7 → `/dev/ttyACM0` @ 9600 NMEA | PASS (NMEA lines; sky fix not verified indoors) |
| IMU BNO055 | I2C `0x28` | PASS (heading readable; mag may need outdoor cal) |
| Front USB cam | Microdia/Sonix → `/dev/video1` | PASS (ffmpeg still) |
| Ground CSI | IMX219 → `/dev/video0` | PASS (`rpicam-still`); one late-night still was dark/blocked |
| Hub | VIA Labs USB2.0 Hub on bus | Present with LiDAR/GPS/cam |

Also present: GoPiGo3 on I2C `0x08`, Logitech Nano, USB flash drive.

### Software smoke results (checkpoint3)

| Capability | Result |
| --- | --- |
| Independent sensor bring-ups | All five PASS (after serial came online) |
| Concurrent five-sensor collector | PASS (12 s smoke; JSONL/CSV + stills) |
| Pathway HSV pavement/grass | Self-test PASS (synthetic boundary); live indoor ground frame **unusable** (dark/blocked) |
| Safety stop monitor | Dry-run PASS (obstacle STOP, sensor-loss STOP, CLEAR); motors untouched |
| `final_pawvigate` supervised demo | Dry-run PASS (straight + bypass plan); first **live** attempt aborted on heading_error (~1 cm) |

**Still open:** outdoor lighting / HSV retune, Demo 1–5 recording, reliable live locomotion, Demo 5 replacement / merge (keep Demo 5 as reference).

---

## Exact new script paths

Base: `/home/pawvigate/Pawvigate_Tests/checkpoint3/`

### Bring-up

| File | Purpose |
| --- | --- |
| `bringup_imu_bno055.py` | BNO055 + jump filter |
| `bringup_lidar_stl19p.py` | STL-19P custom parser |
| `bringup_gps.py` | NMEA sniff |
| `bringup_front_usb_camera.py` | Front UVC still (ffmpeg) |
| `bringup_ground_csi_camera.py` | Ground CSI still (`rpicam-still`) |
| `run_all_bringup.sh` | Runs all bring-ups |

### Integration pieces (Thu)

| File | Purpose |
| --- | --- |
| `collect_five_sensors.py` | Concurrent five-sensor logger (motors never moved; `--enable-motors` refused) |
| `pathway_recognize.py` | Classical HSV pavement vs grass + boundary heuristic |
| `safety_stop_monitor.py` | LiDAR + critical-device STOP/CLEAR (default dry-run) |

### Docs / helpers on Pi

`README.md`, `PATHWAY_README.md`, `SAFETY_README.md`, `sensor-bringup-status.md`, `concurrent-collector-status.md`, `pathway-recognition-status.md`, `safety-stopping-status.md`, plus this handoff mirror.

### Sample artifacts

- Collector: `logs/collect_20261203_233830/` (`sensors.jsonl`, `sensors.csv`, `summary.json`, `captures/`)
- Pathway: `captures/pathway/` (synthetic annotated PASS; live raw dark)
- Safety: `logs/safety_stop_20261203_234131.jsonl` (and `_234137`, `_234141`)

Project-store docs (same content):  
`docs/sensor-bringup-status.md`, `docs/concurrent-collector-status.md`, `docs/pathway-recognition-status.md`, `docs/safety-stopping-status.md`, `docs/thursday-handoff.md`, `docs/project-context.md`, [`docs/final-pawvigate-status.md`](final-pawvigate-status.md)

---

## final_pawvigate (supervised demos / videos)

**Folder:** `/home/pawvigate/Pawvigate_Tests/final_pawvigate/`  
**Status doc:** [`docs/final-pawvigate-status.md`](final-pawvigate-status.md) (mirrored on Pi as `final_pawvigate/final-pawvigate-status.md`)

| File | Role |
| --- | --- |
| `supervised_demo.py` | Straight drive + IMU jump filter + LiDAR/sensor-loss stop + optional `--bypass` |
| `sensors_lidar.py` | STL-19P custom parser |
| `sensors_imu.py` | BNO055 + jump filter |
| `README.md` | Dry-run vs live |
| `logs/` | Run JSONL + summaries |

### Dry-run vs live

```bash
cd /home/pawvigate/Pawvigate_Tests/final_pawvigate
PY=/home/pawvigate/pawvigate-env/bin/python

# Dry-run (default — motors never touched)
$PY supervised_demo.py --distance-cm 80 --dry-seconds 4
$PY supervised_demo.py --bypass --dry-seconds 2

# Live ONLY with BOTH flags + a human watching
$PY supervised_demo.py --enable-motors --i-am-watching --distance-cm 60 --stop-cm 36
```

`--enable-motors` alone is refused. `--i-am-watching` alone stays dry-run.

### First live attempt (Fri ~12:07 AM America/New_York)

- Command: `--enable-motors --i-am-watching --distance-cm 60 --stop-cm 36`
- Outcome: **`STOPPED:heading_error`** (exit 1)
- Distance: ~**1.1 cm** encoder estimate (did not reach 60 cm)
- LiDAR: stayed CLEAR (~81→74 cm)
- Motors: `stop_live` after abort
- Log: `final_pawvigate/logs/supervised_20261204_000726.jsonl`

Retry needs slower DPS / heading tolerance / cal — as a **new** change under `final_pawvigate/` only, not by editing Demo 5.

---

## How to run (on the Pi)

```bash
ssh pawvigate@10.0.0.245
# password: team note

# Most sensor / safety / collector scripts:
PY=/home/pawvigate/pawvigate-env/bin/python
DIR=/home/pawvigate/Pawvigate_Tests/checkpoint3

# 1) Quick all-sensor bring-up
bash $DIR/run_all_bringup.sh

# Or individually:
$PY $DIR/bringup_imu_bno055.py --seconds 5
$PY $DIR/bringup_lidar_stl19p.py --seconds 4
$PY $DIR/bringup_gps.py --port /dev/ttyACM0 --baud 9600 --seconds 5
$PY $DIR/bringup_front_usb_camera.py
$PY $DIR/bringup_ground_csi_camera.py

# 2) Concurrent collector (no motors)
$PY $DIR/collect_five_sensors.py --seconds 20 --hz 5 --camera-period 5

# 3) Pathway recognition — use SYSTEM python3 (Pillow+NumPy not in venv)
python3 $DIR/pathway_recognize.py --selftest
python3 $DIR/pathway_recognize.py --capture   # needs daylight / clear ground view

# 4) Safety monitor (dry-run default)
$PY $DIR/safety_stop_monitor.py --seconds 8 --stop-cm 36
# Sensor-loss proof:
$PY $DIR/safety_stop_monitor.py --seconds 4 --simulate-missing front_cam
# Optional: call robot.stop() only (still no drive):
$PY $DIR/safety_stop_monitor.py --seconds 3 --apply-stop --allow-motors
```

### Ports / conventions

- LiDAR: `/dev/ttyUSB0`, 230400, header `0x54 0x2C`, CRC8 poly `0x4D`
- GPS: `/dev/ttyACM0`, 9600 NMEA (u-blox 7)
- Front cam: `/dev/video1` · Ground CSI: `/dev/video0` (IMX219)
- Physical forward = bottom-camera side; LiDAR front sector ≈ **270°**
- IMU heading increases clockwise; reject jumps > ~20° (Demo 5 pattern)

---

## What remains unresolved

1. **Outdoor lighting / pathway HSV retune** — indoor ground still was dark/blocked; no real sidewalk edge labeled yet.
2. **GPS sky fix** — NMEA present indoors; valid lat/lon outdoors not verified.
3. **IMU mag/accel calibration** — heading works; first live drive aborted on ~15° drift in ~1 s — cal/tolerance/speed still needed.
4. **Safety STOP/CLEAR chatter** — forward median can flicker; add hysteresis / confirm-N before outdoor use.
5. **LiDAR sector re-verify** after remount (angles assumed from Demo 5).
6. **Demo 1–5 outdoor recording** — not started (locomotion, live sensing, sidewalk follow, hazard stop, integrated nav).
7. **Live `final_pawvigate` locomotion** — dry-run OK; first live short drive aborted (`heading_error`); bypass live not tried yet.
8. **OpenCV not in venv** — front cam uses ffmpeg; pathway uses system `python3`.
9. Optional: LCD / speaker still out of scope for essentials.

---

## Suggested Friday integration order

1. **Power + USB hub check** — confirm `/dev/ttyUSB0`, `/dev/ttyACM0`, cameras still present (`lsusb`, `bash run_all_bringup.sh`).
2. **Outdoor static sensor pass** — collector + pathway `--capture` in daylight on sidewalk edge; retune HSV if needed.
3. **Safety hysteresis** — new small patch file only (or flags on `safety_stop_monitor.py`); dry-run then `--apply-stop --allow-motors` while stationary.
4. **Stabilize `final_pawvigate/supervised_demo.py` live straight** (new flags/file only) — then record Demo 1 locomotion.
5. **Demo 2** — wrap `collect_five_sensors` ideas with optional slow motion behind explicit motor flag + safety gate.
6. **Demo 3** — short sidewalk segment using pathway label + IMU/encoders.
7. **Demo 4** — hazard stop using safety monitor / supervised stop decisions.
8. **Demo 5 outdoor** — use `supervised_demo.py --bypass` live or a new copy of Demo 5 logic; leave `demo5_obstacle_course.py` as the proven indoor reference.

Success bar reminder: reliable ~5–10 m controlled sidewalk segment (may shorten), not campus-wide multi-destination nav.

---

## Quick “don’t break these”

- `/home/pawvigate/Pawvigate_Tests/demo5_obstacle_course.py` — indoor COURSE COMPLETE reference  
- All other pre-existing `demo*.py` / `test_*.py` in `Pawvigate_Tests/` root  
- Prefer adding `checkpoint3/outdoor_*.py` or extending **`final_pawvigate/`** only for Friday work

Good luck Friday — start with bring-up + daylight pathway still; live motors only with `--enable-motors --i-am-watching` and a spotter.
