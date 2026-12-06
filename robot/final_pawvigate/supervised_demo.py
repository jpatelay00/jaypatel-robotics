#!/usr/bin/env python3
"""
final_pawvigate — supervised outdoor demo controller (NEW FILE).

Default: DRY-RUN (sensors live, motors never touched).
Live drive ONLY with BOTH:
  --enable-motors --i-am-watching

Capabilities:
  - short straight segment with IMU heading hold (+ jump filter)
  - LiDAR forward stop + critical device / sensor-loss stop
  - optional Demo 5–style box bypass plan (--bypass)

Does not modify Demo 5 or checkpoint3 scripts.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from datetime import datetime, timezone

from sensors_imu import angle_difference, open_imu
from sensors_lidar import LidarScanner

LIDAR_PORT = "/dev/ttyUSB0"
STOP_CM = 36.0
SIDE_STOP_CM = 22.0
DRIVE_DPS = 90
TURN_DPS = 40
KP = 0.8
MAX_CORRECTION = 10.0
WHEEL_DIAMETER_CM = 6.65
MAX_HEADING_ERROR = 15.0
DEFAULT_DISTANCE_CM = 80.0
DEFAULT_LOG_DIR = "/home/pawvigate/Pawvigate_Tests/final_pawvigate/logs"

CRITICAL = {
    "lidar": "/dev/ttyUSB0",
    "front_cam": "/dev/video1",
    "ground_cam": "/dev/video0",
}


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MotorGate:
    """Motors stay off unless dual live flags are set."""

    def __init__(self, enable: bool, watching: bool) -> None:
        self.live = bool(enable and watching)
        self.robot = None
        self.actions: list[str] = []
        if self.live:
            import easygopigo3

            self.robot = easygopigo3.EasyGoPiGo3()
            self.robot.stop()
            self.actions.append("robot_opened_and_stopped")

    def log(self, action: str) -> None:
        self.actions.append(action)

    def stop(self) -> None:
        if self.live and self.robot is not None:
            self.robot.stop()
            self.log("stop_live")
        else:
            self.log("stop_dry")

    def set_dps(self, left: float, right: float) -> None:
        if self.live and self.robot is not None:
            self.robot.set_motor_dps(self.robot.MOTOR_LEFT, left)
            self.robot.set_motor_dps(self.robot.MOTOR_RIGHT, right)
            self.log(f"dps_live L={left:.1f} R={right:.1f}")
        else:
            self.log(f"dps_dry L={left:.1f} R={right:.1f}")

    def encoders(self):
        if self.live and self.robot is not None:
            return (
                self.robot.get_motor_encoder(self.robot.MOTOR_LEFT),
                self.robot.get_motor_encoder(self.robot.MOTOR_RIGHT),
            )
        return (0, 0)

    def distance_cm(self, start) -> float:
        if not self.live:
            return 0.0
        cur = self.encoders()
        avg = (abs(cur[0] - start[0]) + abs(cur[1] - start[1])) / 2.0
        return avg / 360.0 * math.pi * WHEEL_DIAMETER_CM


def check_critical_devices() -> dict:
    return {k: {"path": p, "present": os.path.exists(p)} for k, p in CRITICAL.items()}


def safety_check(scanner: LidarScanner, devices: dict, stop_cm: float) -> dict:
    reasons = []
    missing = [k for k, v in devices.items() if not v["present"]]
    if missing:
        reasons.append("critical_sensor_missing:" + ",".join(missing))

    scanner.update()
    forward = scanner.forward_median()
    age = scanner.last_sample_age("FRONT")
    if forward is None or age is None:
        reasons.append("lidar_no_forward_data")
    elif age > 0.35:
        reasons.append(f"lidar_stale:{age:.2f}s")
    elif forward <= stop_cm:
        reasons.append(f"obstacle_too_close:{forward:.1f}cm")

    # Side clearance for live / bypass awareness
    for side in ("FRONT_LEFT", "FRONT_RIGHT"):
        d = scanner.distance(side)
        if d is not None and d < SIDE_STOP_CM:
            reasons.append(f"side_too_close:{side}:{d:.1f}cm")

    return {
        "action": "STOP" if reasons else "CLEAR",
        "reasons": reasons,
        "forward_cm": forward,
        "age_s": age,
    }


def plan_bypass() -> list[dict]:
    """Demo 5–style wall-aware box bypass steps (planning only in dry-run)."""
    return [
        {"step": "approach", "motion": "forward", "target_cm": 40},
        {"step": "turn_right", "motion": "turn", "direction": "RIGHT", "deg": 90},
        {"step": "shift_right", "motion": "forward", "target_cm": 50},
        {"step": "turn_left", "motion": "turn", "direction": "LEFT", "deg": 90},
        {"step": "pass_box", "motion": "forward", "target_cm": 70},
        {"step": "turn_left", "motion": "turn", "direction": "LEFT", "deg": 90},
        {"step": "return_lane", "motion": "forward", "target_cm": 50},
        {"step": "turn_right", "motion": "turn", "direction": "RIGHT", "deg": 90},
    ]


def forward_segment(
    motors: MotorGate,
    heading_filter,
    scanner: LidarScanner,
    devices: dict,
    target_cm: float,
    stop_cm: float,
    dry_seconds: float,
    log_rows: list,
) -> str:
    """Drive (or simulate) a short straight with heading + safety."""
    target_heading = heading_filter.read()
    start_enc = motors.encoders()
    t0 = time.monotonic()

    if not motors.live:
        # Dry-run: poll sensors for dry_seconds while logging intended DPS
        end = t0 + dry_seconds
        while time.monotonic() < end:
            heading = heading_filter.read()
            safety = safety_check(scanner, devices, stop_cm)
            error = (
                None
                if heading is None or target_heading is None
                else angle_difference(heading, target_heading)
            )
            correction = 0.0
            if error is not None:
                correction = max(-MAX_CORRECTION, min(MAX_CORRECTION, KP * error))
            left = -(DRIVE_DPS - correction)
            right = -(DRIVE_DPS + correction)
            row = {
                "t_utc": utc_iso(),
                "mode": "dry_forward",
                "heading": heading,
                "target_heading": target_heading,
                "heading_error": error,
                "safety": safety,
                "would_dps": {"L": left, "R": right},
            }
            log_rows.append(row)
            if safety["action"] == "STOP":
                motors.stop()
                return "STOPPED:" + ",".join(safety["reasons"])
            motors.set_dps(left, right)
            time.sleep(0.1)
        motors.stop()
        return "DRY_FORWARD_COMPLETE"

    # Live drive
    while True:
        heading = heading_filter.read()
        if heading is None:
            motors.stop()
            return "STOPPED:imu_unavailable"
        if abs(angle_difference(heading, target_heading)) > MAX_HEADING_ERROR:
            motors.stop()
            return "STOPPED:heading_error"

        safety = safety_check(scanner, devices, stop_cm)
        if safety["action"] == "STOP":
            motors.stop()
            return "STOPPED:" + ",".join(safety["reasons"])

        dist = motors.distance_cm(start_enc)
        if dist >= target_cm:
            motors.stop()
            return "FORWARD_COMPLETE"

        if time.monotonic() - t0 > 40.0:
            motors.stop()
            return "STOPPED:forward_timeout"

        error = angle_difference(heading, target_heading)
        correction = max(-MAX_CORRECTION, min(MAX_CORRECTION, KP * error))
        motors.set_dps(-(DRIVE_DPS - correction), -(DRIVE_DPS + correction))
        log_rows.append(
            {
                "t_utc": utc_iso(),
                "mode": "live_forward",
                "heading": heading,
                "dist_cm": dist,
                "safety": safety,
            }
        )
        time.sleep(0.05)


def turn_segment(
    motors: MotorGate,
    heading_filter,
    scanner: LidarScanner,
    devices: dict,
    direction: str,
    degrees: float,
    stop_cm: float,
    dry_seconds: float,
    log_rows: list,
) -> str:
    sign = 1 if direction == "RIGHT" else -1
    if direction == "RIGHT":
        left_dps, right_dps = TURN_DPS, -TURN_DPS
    else:
        left_dps, right_dps = -TURN_DPS, TURN_DPS

    start = heading_filter.read()
    if not motors.live:
        end = time.monotonic() + dry_seconds
        while time.monotonic() < end:
            safety = safety_check(scanner, devices, stop_cm)
            heading = heading_filter.read()
            log_rows.append(
                {
                    "t_utc": utc_iso(),
                    "mode": "dry_turn",
                    "direction": direction,
                    "heading": heading,
                    "safety": safety,
                    "would_dps": {"L": left_dps, "R": right_dps},
                }
            )
            if safety["action"] == "STOP":
                motors.stop()
                return "STOPPED:" + ",".join(safety["reasons"])
            motors.set_dps(left_dps, right_dps)
            time.sleep(0.1)
        motors.stop()
        return f"DRY_TURN_{direction}_COMPLETE"

    accumulated = 0.0
    last = start
    t0 = time.monotonic()
    while True:
        safety = safety_check(scanner, devices, stop_cm)
        if safety["action"] == "STOP":
            motors.stop()
            return "STOPPED:" + ",".join(safety["reasons"])
        heading = heading_filter.read()
        if heading is None:
            motors.stop()
            return "STOPPED:imu_unavailable"
        delta = angle_difference(last, heading)
        accumulated += delta
        last = heading
        if sign * accumulated >= degrees - 5.0:
            motors.stop()
            return f"TURN_{direction}_COMPLETE"
        if time.monotonic() - t0 > 15.0:
            motors.stop()
            return "STOPPED:turn_timeout"
        motors.set_dps(left_dps, right_dps)
        time.sleep(0.05)


def main() -> int:
    parser = argparse.ArgumentParser(description="Supervised final_pawvigate demo")
    parser.add_argument("--enable-motors", action="store_true")
    parser.add_argument("--i-am-watching", action="store_true")
    parser.add_argument("--distance-cm", type=float, default=DEFAULT_DISTANCE_CM)
    parser.add_argument("--stop-cm", type=float, default=STOP_CM)
    parser.add_argument("--bypass", action="store_true", help="Run Demo5-style bypass plan")
    parser.add_argument("--dry-seconds", type=float, default=4.0, help="Per-step dry poll time")
    parser.add_argument("--lidar-port", default=LIDAR_PORT)
    parser.add_argument("--out-dir", default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    if args.enable_motors and not args.i_am_watching:
        print("REFUSING: --enable-motors requires --i-am-watching")
        return 2
    if args.i_am_watching and not args.enable_motors:
        print("NOTE: --i-am-watching alone keeps DRY-RUN (need both flags for motors)")

    live = bool(args.enable_motors and args.i_am_watching)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    os.makedirs(args.out_dir, exist_ok=True)
    log_path = os.path.join(args.out_dir, f"supervised_{stamp}.jsonl")
    summary_path = os.path.join(args.out_dir, f"supervised_{stamp}_summary.json")

    print("=== final_pawvigate supervised demo ===")
    print(f"mode={'LIVE MOTORS' if live else 'DRY-RUN'}")
    print(f"distance_cm={args.distance_cm} stop_cm={args.stop_cm} bypass={args.bypass}")
    print(f"log={log_path}")

    devices = check_critical_devices()
    print("devices:", json.dumps(devices))

    motors = MotorGate(args.enable_motors, args.i_am_watching)
    scanner = None
    log_rows: list = []
    results: list[str] = []

    try:
        imu, heading_filter = open_imu()
        h0 = heading_filter.read()
        print(f"IMU heading={h0} cal={imu.calibration_status}")

        scanner = LidarScanner(args.lidar_port)
        scanner.refresh(0.6)
        print(
            f"LiDAR FRONT={scanner.forward_median()} "
            f"valid={scanner.valid_packets}"
        )

        if args.bypass:
            plan = plan_bypass()
        else:
            plan = [{"step": "straight", "motion": "forward", "target_cm": args.distance_cm}]

        print("plan:", [p["step"] for p in plan])

        for step in plan:
            print("----", step["step"], step["motion"])
            if step["motion"] == "forward":
                outcome = forward_segment(
                    motors,
                    heading_filter,
                    scanner,
                    devices,
                    step.get("target_cm", args.distance_cm),
                    args.stop_cm,
                    args.dry_seconds,
                    log_rows,
                )
            elif step["motion"] == "turn":
                outcome = turn_segment(
                    motors,
                    heading_filter,
                    scanner,
                    devices,
                    step.get("direction", "RIGHT"),
                    float(step.get("deg", 90)),
                    args.stop_cm,
                    min(args.dry_seconds, 2.0),
                    log_rows,
                )
            else:
                outcome = "SKIPPED_UNKNOWN"
            print("outcome:", outcome)
            results.append(f"{step['step']}:{outcome}")
            if outcome.startswith("STOPPED"):
                break

    except Exception as exc:
        motors.stop()
        results.append(f"ERROR:{exc}")
        print("ERROR:", exc)
    finally:
        motors.stop()
        if scanner is not None:
            scanner.close()

    with open(log_path, "w", encoding="utf-8") as fh:
        for row in log_rows:
            fh.write(json.dumps(row, default=str) + "\n")

    summary = {
        "mode": "LIVE" if live else "DRY-RUN",
        "results": results,
        "log": log_path,
        "devices": devices,
        "motor_actions_sample": motors.actions[:20],
        "motor_action_count": len(motors.actions),
        "rows": len(log_rows),
        "pass": any(
            r.endswith("COMPLETE") or "DRY_" in r and "COMPLETE" in r for r in results
        )
        or (
            not live
            and len(log_rows) > 0
            and not any(r.startswith("ERROR") for r in results)
        ),
    }
    # Tighten PASS: dry-run OK if we logged sensor ticks and finished or stopped safely
    if not live:
        summary["pass"] = len(log_rows) > 0 and not any(
            r.startswith("ERROR") for r in results
        )

    with open(summary_path, "w", encoding="utf-8") as sfh:
        json.dump(summary, sfh, indent=2, default=str)

    print("--- summary ---")
    print(json.dumps(summary, indent=2, default=str))
    print(f"summary={summary_path}")
    if summary["pass"]:
        print("PASS: supervised demo dry/live run completed without hard error")
        return 0
    print("FAIL")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
