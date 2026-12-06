# Safety stop monitor

NEW script: `safety_stop_monitor.py`  
Default **dry-run** (log-only). Never drives. Demo 5 untouched.

## Run

```bash
# Live LiDAR dry-run (recommended smoke)
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py \
  --seconds 8 --stop-cm 36

# Prove STOP on sensor-loss (still dry-run)
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py \
  --seconds 4 --simulate-missing front_cam

# Prove STOP on close threshold without moving robot
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py \
  --seconds 4 --stop-cm 200

# Optional: on STOP call EasyGoPiGo3.stop() only (no drive)
/home/pawvigate/pawvigate-env/bin/python \
  /home/pawvigate/Pawvigate_Tests/checkpoint3/safety_stop_monitor.py \
  --seconds 3 --apply-stop --allow-motors
```

Logs: `/home/pawvigate/Pawvigate_Tests/checkpoint3/logs/safety_stop_*.jsonl`
