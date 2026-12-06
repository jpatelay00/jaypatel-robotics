# Checkpoint 3 — sensor bring-up (NEW files only)

Independent, **non-moving** checks for the five primary sensors. Existing Demo 5 scripts are untouched.

| Script | Sensor | Motors |
| --- | --- | --- |
| `bringup_imu_bno055.py` | BNO055 I2C | unused |
| `bringup_lidar_stl19p.py` | STL-19P custom serial protocol | unused |
| `bringup_gps.py` | USB GNSS NMEA | unused |
| `bringup_front_usb_camera.py` | Front USB UVC | unused |
| `bringup_ground_csi_camera.py` | Ground CSI IMX219 | unused |
| `run_all_bringup.sh` | runs all above | unused |

```bash
source /home/pawvigate/pawvigate-env/bin/activate
cd /home/pawvigate/Pawvigate_Tests/checkpoint3
./run_all_bringup.sh
```

Captures land in `captures/`. Logs in `logs/`.
