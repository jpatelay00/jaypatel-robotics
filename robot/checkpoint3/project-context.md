# Pawvigate — Project Context

Autonomous pedestrian guidance robot for Introduction to Robotics at Georgia State University. Goal: guide pedestrians through campus while detecting obstacles, recognizing pathways, and navigating toward destinations.

**Deadline:** December 7, 2026. Scope reduced: controlled outdoor sidewalk demos, not four-destination campus navigation or road crossings.

## Current status (Thu Dec 3, 2026 night)

Wed–Thu sensor bring-up / collector / pathway / safety landed as **new** scripts under `/home/pawvigate/Pawvigate_Tests/checkpoint3/`. All five primary sensors smoke-passed on the Pi after USB hub + LiDAR + GPS reconnected. **Demo 5 untouched.** Outdoor demos and Friday controller integration still open.

Full teammate handoff: [`docs/thursday-handoff.md`](thursday-handoff.md).

## Hardware

| Component | Detail |
| --- | --- |
| Compute | Raspberry Pi 3 Model B |
| Platform | Dexter Industries GoPiGo3 (2 motors, encoders, rear caster) |
| LiDAR | LDROBOT STL-19P (USB serial) → `/dev/ttyUSB0` (CP2102) |
| IMU | Bosch BNO055 (I2C `0x28`, Adafruit CircuitPython) |
| GPS | u-blox 7 USB GNSS → `/dev/ttyACM0` @ 9600 NMEA |
| Front camera | Microdia/Sonix USB UVC → `/dev/video1` |
| Ground camera | Pi Camera Module **V2 IMX219** via CSI → `/dev/video0` |
| USB hub | VIA Labs USB2.0 Hub seen on bus (Waveshare hub in kit) |
| Display | Waveshare 3.2-inch HDMI LCD (optional) |
| Speaker | External (optional) |

Primary sensors: GPS, front camera, ground camera, LiDAR, IMU. Encoders estimate distance.

## Software on the Pi

- OS: Raspberry Pi OS / Raspbian for Robots
- Python 3 venv: `/home/pawvigate/pawvigate-env/`
- Tests: `/home/pawvigate/Pawvigate_Tests/`
- Libraries: `easygopigo3`, `adafruit_bno055`, `pyserial`
- Working Demo 5 controller: `/home/pawvigate/Pawvigate_Tests/demo5_obstacle_course.py`
- **Do not overwrite Demo 5.** New experiments get separate scripts. No RPLIDAR library for STL-19P.

## Hardware conventions

- Bottom-camera side = physical front
- Negative DPS on both wheels = forward
- In-place right turn: left +, right −; left turn opposite
- IMU heading increases clockwise
- Calibrated LiDAR angles (re-verify after remount): Front 270°, FR 315°, R 0°, RR 45°, Rear 90°, RL 135°, L 180°, FL 225°
- LiDAR: `/dev/ttyUSB0`, 230400 baud, 47-byte packets, header `0x54 0x2C`, CRC8 poly `0x4D`, 12 ranges/packet
- BNO055 can jump ~112°; keep existing jump rejection

## Proven so far

Motors, encoder straight-line, IMU turns, square-lap, fixed-distance sequences, live LiDAR obstacles, stationary obstacle bypass, route recovery, heading-jump rejection, auto motor shutdown. Demo 5 Trial 6 cardboard bypass completed (COURSE COMPLETE).

## Outdoor sensor roles

| Sensor | Role |
| --- | --- |
| GPS | Location and direction to destination (insufficient alone downtown) |
| IMU | Heading and turns |
| LiDAR | Obstacles and clearance |
| Front camera | Environment ahead (basic) |
| Ground camera | Pavement / grass / pathway edges |
| Encoders | Distance |

## Final five demos

1. **Outdoor locomotion** — straight line, turns, heading on pavement (encoders + IMU)
2. **Live environmental sensing** — move outdoors while collecting all five sensors
3. **Sidewalk recognition and following** — short sidewalk segment (ground camera + IMU + encoders)
4. **Safety and hazard response** — stop on obstacle, blocked path, or critical sensor loss
5. **Integrated outdoor navigation** — sidewalk + stationary obstacle bypass + recover direction

## Priority table

Essential: outdoor locomotion, LiDAR avoidance, IMU heading, ground-camera pathway recognition, safety stop, concurrent acquisition, GPS tracking.  
Basic: front-camera recognition.  
Optional: LCD, speaker.  
Stretch: GPS waypoint following.  
Future: four-destination campus nav.  
Out of scope: autonomous road crossing / moving traffic.

## Success bar

Travel a controlled ~5–10 m sidewalk segment, collect sensor data, recognize pathway boundaries, stop for hazards, bypass a stationary obstacle, and continue. Distance may shorten for reliability.

## Source handoff

Checkpoint brief: `/cursor/stores/self/uploads/Pawvigate_Checkpoint3_What we have and tasks at hand.pdf`
