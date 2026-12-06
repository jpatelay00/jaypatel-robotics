# Concurrent five-sensor collector status (PAW-3)

**When:** Thursday Dec 3, 2026, ~11:38 PM America/New_York  
**Host:** `pawvigate@10.0.0.245`  
**Rule:** new files only under `/home/pawvigate/Pawvigate_Tests/checkpoint3/`

## Script

`/home/pawvigate/Pawvigate_Tests/checkpoint3/collect_five_sensors.py`

- Threads: BNO055 (jump filter), STL-19P custom parser on `/dev/ttyUSB0` @ 230400, NMEA on `/dev/ttyACM0` @ 9600, parallel front ffmpeg + ground `rpicam-still`
- Logs: JSONL + CSV on shared `t_mono` / `t_utc` timebase; periodic camera stills
- Motors: **never moved**; `--enable-motors` is refused

## Smoke run

```bash
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/collect_five_sensors.py \
  --seconds 12 --hz 2 --camera-period 4 --imu-hz 10
```

**Result: PASS** (all five sensors produced data)

| Check | Result |
| --- | --- |
| imu_heading | true |
| lidar_packets | true |
| gps_nmea | true |
| front_camera | true |
| ground_camera | true |

**Sample log dir:** `/home/pawvigate/Pawvigate_Tests/checkpoint3/logs/collect_20261203_233830/`

- `sensors.jsonl`
- `sensors.csv`
- `summary.json`
- `captures/` (front_*.jpg, ground_*.jpg)

Notes: first camera pair appeared ~10 s into the 12 s run (capture latency); IMU/LiDAR/GPS were live within ~1–2 s. Parallel camera capture added after the smoke run for faster stills on subsequent runs.
