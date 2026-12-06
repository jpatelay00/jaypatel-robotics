# Pawvigate - Autonomous Campus Guide Robot

Georgia State University
CSC 4120 - Introduction to Robotics
Fall 2026 | Team 8

## Team Members

- Saquib Ahmed
- Nitesh Kumar
- Jay Patel
- Anees Ibrahim Syed

## Project Overview

Pawvigate is a multi-sensor autonomous robotic prototype
designed to explore pedestrian navigation in campus environments.

## Hardware

- Raspberry Pi 3 Model B
- GoPiGo3 robotic platform
- Wheel encoders
- BNO055 IMU
- STL-19P LiDAR
- Front-facing USB camera
- Bottom-facing CSI camera
- u-blox 7 GPS receiver

## Repository Structure

- Root Python scripts: Checkpoint 2 demonstrations and movement tests.
- checkpoint3/: Sensor bring-up, diagnostics and initial integration.
- final_pawvigate/: Integrated perception, navigation and GPS software.
- final_pawvigate/templates/: GPS tracking dashboard.

## Checkpoint 3 Demonstrations

| Demonstration | Main Source File |
| --- | --- |
| GPS localization | gps_tracker.py |
| Integrated outdoor perception | demo1_integrated_v5.py |
| Original obstacle avoidance | demo5_obstacle_course.py |
| Optimized obstacle avoidance | demo5_optimized.py |

## Current Capabilities

- Encoder-based autonomous movement
- IMU heading correction
- LiDAR obstacle detection
- Automatic stopping, waiting and resumption
- Autonomous obstacle bypass and route recovery
- Dual-camera environmental perception
- Automatic obstacle photography
- Live GPS tracking and visualization

## Known Limitations

- GPS readings fluctuate over short distances.
- Visual perception currently uses heuristic image processing.
- Intermittent LiDAR communication interruptions require further investigation.
- Complete autonomous campus navigation remains future work.

## Safety

This is an experimental robotics research prototype.
Motor-enabled scripts require supervision, a controlled
testing environment and an accessible physical power cutoff.
Earlier experimental scripts are retained for reference
and are not recommended for unsupervised operation.

## Future Work

- Campus-specific visual training datasets
- Machine learning-based pathway recognition
- GPS, IMU and encoder sensor fusion
- Mobile application integration
- Full campus route planning and navigation
