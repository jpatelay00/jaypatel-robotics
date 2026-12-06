# Safety stopping status (PAW-6)

**When:** Thursday Dec 3, 2026, ~11:41 PM America/New_York  
**Host:** `pawvigate@10.0.0.245`  
**Rule:** new files only under `/home/pawvigate/Pawvigate_Tests/checkpoint3/` (Demo 5 untouched)  
**Outdoor demos:** not started

## Scripts

| Path | Role |
| --- | --- |
| `/home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py` | LiDAR + critical-sensor safety monitor |
| `/home/pawvigate/Pawvigate_Tests/checkpoint3/SAFETY_README.md` | How to run |

## Behavior

- Custom STL-19P parser on `/dev/ttyUSB0` @ 230400 (forward sector ~270° ±15°)
- Checks device presence: LiDAR port, front cam `/dev/video1`, ground cam `/dev/video0` (GPS optional via `--require`)
- **STOP** if: forward clearance ≤ `--stop-cm` (default 36), LiDAR stale/missing, or critical device missing
- **Default dry-run:** log STOP/CLEAR only; motors never touched
- Real `EasyGoPiGo3.stop()` only with **both** `--apply-stop` and `--allow-motors` (still no driving)

## How to run

```bash
# Recommended dry-run smoke (live LiDAR)
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py \
  --seconds 8 --stop-cm 36

# Sensor-loss path
.../safety_stop_monitor.py --seconds 4 --simulate-missing front_cam

# Force obstacle STOP via high threshold (no motion)
.../safety_stop_monitor.py --seconds 4 --stop-cm 200

# Optional hardware stop() only
.../safety_stop_monitor.py --seconds 3 --apply-stop --allow-motors
```

Logs: `/home/pawvigate/Pawvigate_Tests/checkpoint3/logs/safety_stop_*.jsonl` (+ `*_summary.json`)

## Smoke results (dry-run)

| Test | Result | Sample log |
| --- | --- | --- |
| Live `--stop-cm 36` | PASS — alternated CLEAR (~46 cm) and STOP (close returns ~7–10 cm); motors untouched | `logs/safety_stop_20261203_234131.jsonl` |
| `--simulate-missing front_cam` | PASS — sustained STOP (`critical_sensor_missing:front_cam`) | `logs/safety_stop_20261203_234137.jsonl` |
| `--stop-cm 200` | PASS — sustained STOP (obstacle threshold) | `logs/safety_stop_20261203_234141.jsonl` |

## Limits

- Forward median can flicker if sparse/noisy near-field returns; may need stricter sector filters before outdoor use
- Device checks are node presence, not full frame/NMEA health
- `--apply-stop` not exercised on hardware in this smoke (kept dry-run)
- Not yet fused with pathway recognition or Demo 2 outdoor controller

## Next

Wire this decision into a new outdoor live-sensing wrapper (still separate from Demo 5); add hysteresis / confirm-N samples to reduce STOP/CLEAR chatter.
