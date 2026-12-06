#!/usr/bin/env python3
"""
Checkpoint 3 — safety stopping monitor (NEW FILE).

Monitors STL-19P forward clearance and critical sensor availability.
Commands STOP when:
  - forward obstacle closer than --stop-cm, or
  - LiDAR data is stale / missing, or
  - a required critical device node is missing

DEFAULT: dry-run / log-only (motors never touched).
Optional --apply-stop: call EasyGoPiGo3.stop() only (no driving).

Does NOT modify Demo 5. Custom LiDAR parser (no RPLIDAR lib).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from collections import deque
from datetime import datetime, timezone

import serial


HEADER = b"\x54\x2c"
PACKET_SIZE = 47
LIDAR_PORT = "/dev/ttyUSB0"
LIDAR_BAUD = 230400
FORWARD_ANGLE = 270.0
ANGLE_TOLERANCE = 15.0
MIN_CONFIDENCE = 20
MAX_DATA_AGE_S = 0.35
MIN_FRESH_POINTS = 3

DEFAULT_STOP_CM = 36.0
DEFAULT_LOG_DIR = "/home/pawvigate/Pawvigate_Tests/checkpoint3/logs"

CRITICAL_DEVICES = {
    "lidar_port": "/dev/ttyUSB0",
    "gps_port": "/dev/ttyACM0",
    "front_cam": "/dev/video1",
    "ground_cam": "/dev/video0",
}


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x4D) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def check_devices(required: list[str]) -> dict:
    status = {}
    for name in required:
        path = CRITICAL_DEVICES[name]
        status[name] = {"path": path, "present": os.path.exists(path)}
    return status


def decide(
    forward_cm: float | None,
    fresh_points: int,
    data_age_s: float | None,
    device_status: dict,
    stop_cm: float,
    max_age_s: float,
) -> dict:
    reasons = []

    missing = [k for k, v in device_status.items() if not v["present"]]
    if missing:
        reasons.append("critical_sensor_missing:" + ",".join(missing))

    if data_age_s is None:
        reasons.append("lidar_no_data")
    elif data_age_s > max_age_s:
        reasons.append(f"lidar_stale:{data_age_s:.2f}s")

    if fresh_points < MIN_FRESH_POINTS and "lidar_no_data" not in reasons:
        # Only add if we aren't already no-data; stale may still have few points
        if data_age_s is not None and data_age_s <= max_age_s:
            reasons.append(f"lidar_insufficient_fresh:{fresh_points}")

    if forward_cm is not None and forward_cm <= stop_cm:
        reasons.append(f"obstacle_too_close:{forward_cm:.1f}cm<= {stop_cm:.1f}cm")

    action = "STOP" if reasons else "CLEAR"
    return {
        "action": action,
        "reasons": reasons,
        "forward_cm": forward_cm,
        "fresh_points": fresh_points,
        "data_age_s": data_age_s,
    }


class LidarForwardMonitor:
    def __init__(self, port: str, baud: int) -> None:
        self.ser = serial.Serial(port, baud, timeout=0.05)
        time.sleep(0.2)
        self.ser.reset_input_buffer()
        self.buffer = bytearray()
        self.forward = deque(maxlen=60)
        self.valid = 0
        self.invalid = 0

    def close(self) -> None:
        self.ser.close()

    def poll(self) -> None:
        waiting = self.ser.in_waiting
        chunk = self.ser.read(waiting or 64)
        if chunk:
            self.buffer.extend(chunk)

        while len(self.buffer) >= PACKET_SIZE:
            pos = self.buffer.find(HEADER)
            if pos < 0:
                self.buffer = self.buffer[-1:]
                break
            if pos > 0:
                del self.buffer[:pos]
            if len(self.buffer) < PACKET_SIZE:
                break

            packet = bytes(self.buffer[:PACKET_SIZE])
            if crc8(packet[:46]) != packet[46]:
                self.invalid += 1
                del self.buffer[0]
                continue

            del self.buffer[:PACKET_SIZE]
            self.valid += 1
            now = time.monotonic()

            start_angle = int.from_bytes(packet[4:6], "little") / 100.0
            end_angle = int.from_bytes(packet[42:44], "little") / 100.0
            span = (end_angle - start_angle) % 360.0

            for i in range(12):
                offset = 6 + i * 3
                angle = (start_angle + span * i / 11.0) % 360.0
                distance_cm = (
                    int.from_bytes(packet[offset : offset + 2], "little") / 10.0
                )
                confidence = packet[offset + 2]
                diff = ((angle - FORWARD_ANGLE + 180.0) % 360.0) - 180.0
                if (
                    abs(diff) <= ANGLE_TOLERANCE
                    and 5.0 <= distance_cm <= 1200.0
                    and confidence >= MIN_CONFIDENCE
                ):
                    self.forward.append((now, distance_cm))

    def snapshot(self, max_age_s: float) -> tuple[float | None, int, float | None]:
        now = time.monotonic()
        while self.forward and now - self.forward[0][0] > max_age_s:
            self.forward.popleft()
        if not self.forward:
            return None, 0, None
        dists = [d for _, d in self.forward]
        age = now - self.forward[-1][0]
        return statistics.median(dists), len(dists), age


def maybe_apply_stop(apply: bool, dry_run: bool) -> str:
    if dry_run or not apply:
        return "motors_untouched"
    try:
        import easygopigo3

        robot = easygopigo3.EasyGoPiGo3()
        robot.stop()
        return "gopigo_stop_called"
    except Exception as exc:
        return f"gopigo_stop_failed:{exc}"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safety stop monitor (default dry-run, no driving)"
    )
    parser.add_argument("--seconds", type=float, default=8.0)
    parser.add_argument("--hz", type=float, default=10.0)
    parser.add_argument("--stop-cm", type=float, default=DEFAULT_STOP_CM)
    parser.add_argument("--max-age", type=float, default=MAX_DATA_AGE_S)
    parser.add_argument("--lidar-port", default=LIDAR_PORT)
    parser.add_argument(
        "--require",
        default="lidar_port,front_cam,ground_cam",
        help="Comma list of critical devices: lidar_port,gps_port,front_cam,ground_cam",
    )
    parser.add_argument(
        "--apply-stop",
        action="store_true",
        help="On STOP decisions, call EasyGoPiGo3.stop() only (still no driving)",
    )
    parser.add_argument(
        "--allow-motors",
        action="store_true",
        help="Required together with --apply-stop to touch the robot API",
    )
    parser.add_argument(
        "--simulate-missing",
        default="",
        help="Comma device names to pretend missing (decision test)",
    )
    parser.add_argument("--out-dir", default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    dry_run = not (args.apply_stop and args.allow_motors)
    if args.apply_stop and not args.allow_motors:
        print("NOTE: --apply-stop ignored without --allow-motors (staying dry-run)")

    required = [x.strip() for x in args.require.split(",") if x.strip()]
    for name in required:
        if name not in CRITICAL_DEVICES:
            print(f"FAIL: unknown device key {name}")
            return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    os.makedirs(args.out_dir, exist_ok=True)
    log_path = os.path.join(args.out_dir, f"safety_stop_{stamp}.jsonl")
    summary_path = os.path.join(args.out_dir, f"safety_stop_{stamp}_summary.json")

    print("=== checkpoint3 safety stop monitor ===")
    print(f"mode={'DRY-RUN' if dry_run else 'APPLY-STOP-ONLY'}")
    print(f"stop_cm={args.stop_cm} max_age={args.max_age}s require={required}")
    print(f"log={log_path}")

    device_status = check_devices(required)
    sim_missing = {x.strip() for x in args.simulate_missing.split(",") if x.strip()}
    for name in sim_missing:
        if name in device_status:
            device_status[name]["present"] = False
            device_status[name]["simulated_missing"] = True

    print("devices:", json.dumps(device_status))

    monitor = None
    try:
        monitor = LidarForwardMonitor(args.lidar_port, LIDAR_BAUD)
    except Exception as exc:
        print(f"LiDAR open failed: {exc}")
        # Still run decision loop treating lidar as unavailable
        monitor = None

    period = 1.0 / max(args.hz, 1.0)
    end = time.monotonic() + args.seconds
    stop_count = 0
    clear_count = 0
    last_action = None
    motor_notes = []

    with open(log_path, "w", encoding="utf-8") as fh:
        while time.monotonic() < end:
            if monitor is not None:
                monitor.poll()
                forward_cm, fresh, age = monitor.snapshot(args.max_age)
                valid = monitor.valid
                invalid = monitor.invalid
            else:
                forward_cm, fresh, age = None, 0, None
                valid = invalid = 0

            decision = decide(
                forward_cm,
                fresh,
                age,
                device_status,
                args.stop_cm,
                args.max_age,
            )
            motor_note = "none"
            if decision["action"] == "STOP":
                stop_count += 1
                motor_note = maybe_apply_stop(args.apply_stop, dry_run)
                if motor_note != "none":
                    motor_notes.append(motor_note)
            else:
                clear_count += 1

            row = {
                "t_utc": utc_iso(),
                "t_mono": round(time.monotonic(), 3),
                "decision": decision,
                "lidar_valid_packets": valid,
                "lidar_invalid_packets": invalid,
                "devices": device_status,
                "motor": motor_note,
                "dry_run": dry_run,
            }
            fh.write(json.dumps(row) + "\n")

            if decision["action"] != last_action:
                print(
                    f"{decision['action']}: fwd={decision['forward_cm']} "
                    f"age={decision['data_age_s']} reasons={decision['reasons']} "
                    f"motor={motor_note}"
                )
                last_action = decision["action"]

            time.sleep(period)

    if monitor is not None:
        monitor.close()

    summary = {
        "log": log_path,
        "seconds": args.seconds,
        "stop_cm": args.stop_cm,
        "dry_run": dry_run,
        "stop_ticks": stop_count,
        "clear_ticks": clear_count,
        "devices": device_status,
        "motor_notes": list(dict.fromkeys(motor_notes)),
        "final_action": last_action,
        "pass_criteria": {
            "ran": True,
            "lidar_opened": monitor is not None,
            "produced_decisions": (stop_count + clear_count) > 0,
        },
    }
    with open(summary_path, "w", encoding="utf-8") as sfh:
        json.dump(summary, sfh, indent=2)

    print("--- summary ---")
    print(json.dumps(summary, indent=2))
    print(f"summary={summary_path}")

    if stop_count + clear_count <= 0:
        print("FAIL: no decisions logged")
        return 1
    print("PASS: safety monitor produced STOP/CLEAR decisions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
