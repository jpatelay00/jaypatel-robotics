# Sensor bring-up status (Checkpoint 3)

**Updated:** Thursday Dec 3, 2026, ~11:38 PM America/New_York (PAW-3 concurrent collector smoke PASS)  
**Earlier:** serial re-check ~11:37 PM; first inventory ~8:23 PM America/New_York  
**Host:** `pawvigate@10.0.0.245` (Raspberry Pi, same LAN as self-hosted Mac)  
**SSH:** OK  
**Rule followed:** existing `/home/pawvigate/Pawvigate_Tests/*.py` left read-only; all new work under `checkpoint3/`

## Device inventory (live @ 11:37 PM)

| Bus / node | What we saw |
| --- | --- |
| USB hub | VIA Labs `2109:2817` USB2.0 Hub (on Pi port 1-1.2) |
| LiDAR | Silicon Labs CP2102 `10c4:ea60` → **`/dev/ttyUSB0`** |
| GPS | u-blox 7 `1546:01a7` → **`/dev/ttyACM0`** |
| Front camera | Microdia/Sonix `0c45:6340` (back on bus) |
| Other USB | Logitech Nano; Silicon Motion flash; Jieli `4c4a:4155` UACDemoV1.0; onboard SMSC hub/ethernet |
| CSI / I2C | IMX219 ground cam; BNO055 `0x28`; GoPiGo `0x08` (from earlier bring-up) |

### LiDAR / GPS bring-up re-run (11:37 PM)

| Sensor | Port | Result |
| --- | --- | --- |
| LiDAR STL-19P | `/dev/ttyUSB0` @ 230400 | **PASS** — 2091 valid packets, forward median ~45.3 cm |
| GPS u-blox 7 | `/dev/ttyACM0` @ 9600 | **PASS** — 46 NMEA lines (sample `$GPTXT` u-blox banner) |

## Device inventory (earlier @ 8:23 PM — historical)

| Bus / node | What we saw |
| --- | --- |
| USB | Microdia/Sonix `0c45:6340` USB 2.0 Camera; Logitech Nano Receiver; Silicon Motion flash drive; onboard SMSC hub/ethernet |
| USB serial | **None** at that time — no `/dev/ttyUSB*`, no `/dev/ttyACM*` |
| CSI | `unicam` → `/dev/video0`; I2C `10-0010` = **imx219** (Pi Camera Module V2) |
| USB video | UVC → `/dev/video1` (+ `/dev/video2`) |
| I2C (`busio` scan on SCL/SDA) | `0x08` (GoPiGo3), **`0x28` (BNO055)** |
| Waveshare USB hub / LiDAR / GPS | Were **not present** at 8:23 PM |

`i2cdetect` CLI is not installed; I2C was probed via Python `busio` instead.

## Existing scripts noted (not modified)

Under `/home/pawvigate/Pawvigate_Tests/`: `demo1_square_lap.py`, `demo2_imu_corrected.py`, `demo3_lidar.py`, `demo4_stop_resume.py`, `demo5_imu_lidar.py`, **`demo5_obstacle_course.py`** (working Demo 5), `demo5_right_turn.py`, `demo5_scan.py`, `demo5_trial1_backup.py`, plus smaller `test_*.py` motion helpers.

LiDAR/IMU patterns studied read-only from Demo 3/5 (STL-19P 47-byte packets, CRC8 `0x4D`, BNO055 jump rejection ~`MAX_HEADING_STEP=20`).

## New scripts on the Pi

Directory: `/home/pawvigate/Pawvigate_Tests/checkpoint3/`

| Path | Role |
| --- | --- |
| `bringup_imu_bno055.py` | BNO055 heading sample + jump rejection (no motors) |
| `bringup_lidar_stl19p.py` | Custom STL-19P parser (no RPLIDAR lib, no motors) |
| `bringup_gps.py` | USB GNSS NMEA sniff (no motors) |
| `bringup_front_usb_camera.py` | Front UVC still via ffmpeg (OpenCV not installed) |
| `bringup_ground_csi_camera.py` | Ground CSI still via `rpicam-still` |
| `run_all_bringup.sh` | Runs all of the above |
| `collect_five_sensors.py` | **PAW-3** concurrent five-sensor collector (motors stopped) |
| `README.md` | Short usage |
| `captures/front_usb.jpg` | Front camera still (PASS evidence) |
| `captures/ground_csi.jpg` | Ground CSI still (PASS evidence) |
| `logs/bringup_summary_20261203_202306.txt` | Full run log |
| `logs/collect_20261203_233830/` | Collector smoke JSONL/CSV/summary + stills |
| `sensor-bringup-status.md` | Mirror of this handoff |

See also: `docs/concurrent-collector-status.md` in the Project store.

## Per-sensor pass/fail

| Sensor | Status | Evidence / notes |
| --- | --- | --- |
| IMU (BNO055) | **PASS** | Address `0x28`; euler readable; pitch/roll ~(-3°, 5.5°); heading samples accepted; gyro cal advanced to 3; mag/accel still 0 — needs motion/figure-8 outdoors. Temp report `-101` is suspicious but bus + euler work. |
| Front USB camera | **PASS** | `/dev/video1` capture → `captures/front_usb.jpg` (~35 KB) via ffmpeg |
| Ground CSI camera | **PASS** | IMX219; `rpicam-still` → `captures/ground_csi.jpg` (~54 KB) |
| LiDAR (STL-19P) | **PASS** (11:37 PM) | `/dev/ttyUSB0` CP2102; 2091 valid packets |
| GPS / GNSS | **PASS** (11:37 PM) | `/dev/ttyACM0` u-blox 7; NMEA at 9600 |

Motors were never commanded by these bring-up scripts.

## Blockers

1. ~~Plug LiDAR / GPS~~ — resolved at 11:37 PM.
2. Optional: install `opencv-python` in the venv later for in-process USB frames; ffmpeg path already works.
3. Re-verify LiDAR sector angles after remount (forward median was ~45 cm indoors — expected).
4. Confirm GPS gets a sky fix outdoors (`$GPGGA`/`$GNRMC` with valid coords; indoor NMEA banner alone is enough for bring-up).

## Concurrent collector (PAW-3) — done for smoke

`collect_five_sensors.py` smoke-ran 12 s: **all five PASS**.  
Sample: `/home/pawvigate/Pawvigate_Tests/checkpoint3/logs/collect_20261203_233830/`

**Next (not this script):** pathway recognition / safety stop / outdoor Demo wiring — still do not overwrite Demo 5; keep motors gated.

## Run command used

```bash
bash /home/pawvigate/Pawvigate_Tests/checkpoint3/run_all_bringup.sh
```
