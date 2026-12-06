#!/usr/bin/env python3
"""
Checkpoint 3 — concurrent five-sensor collector (NEW FILE).

Collects IMU (BNO055), STL-19P LiDAR, GPS (u-blox NMEA), front USB camera,
and ground CSI camera on a shared timebase. Motors are never moved.

Usage:
  /home/pawvigate/pawvigate-env/bin/python collect_five_sensors.py --seconds 15
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import subprocess
import threading
import time
from collections import deque
from datetime import datetime, timezone
from shutil import which

import adafruit_bno055
import board
import busio
import serial


# --- LiDAR (STL-19P custom protocol; NOT RPLIDAR) ---
LIDAR_HEADER = b"\x54\x2c"
LIDAR_PACKET_SIZE = 47
LIDAR_PORT_DEFAULT = "/dev/ttyUSB0"
LIDAR_BAUD = 230400
FORWARD_ANGLE = 270.0
ANGLE_TOLERANCE = 15.0
MIN_CONFIDENCE = 20

# --- GPS ---
GPS_PORT_DEFAULT = "/dev/ttyACM0"
GPS_BAUD = 9600

# --- IMU jump filter (Demo 5 pattern) ---
MAX_HEADING_STEP = 20.0

DEFAULT_OUT_DIR = "/home/pawvigate/Pawvigate_Tests/checkpoint3/logs"


def utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def angle_difference(start: float, end: float) -> float:
    return (end - start + 180.0) % 360.0 - 180.0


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


class HeadingFilter:
    def __init__(self) -> None:
        self.last = None
        self.rejected = 0
        self.accepted = 0

    def update(self, raw):
        if raw is None:
            return None, "none"
        if self.last is None:
            self.last = raw
            self.accepted += 1
            return raw, "init"
        jump = abs(angle_difference(self.last, raw))
        if jump > MAX_HEADING_STEP:
            self.rejected += 1
            return self.last, f"jump_rejected:{jump:.1f}"
        self.last = raw
        self.accepted += 1
        return raw, "ok"


class SharedState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.t0 = time.monotonic()
        self.imu = {
            "heading": None,
            "status": "init",
            "euler": None,
            "cal": None,
            "age_s": None,
            "mono": None,
        }
        self.lidar = {
            "forward_cm": None,
            "valid_packets": 0,
            "invalid_packets": 0,
            "fresh_forward": 0,
            "age_s": None,
            "mono": None,
        }
        self.gps = {
            "nmea": None,
            "nmea_count": 0,
            "age_s": None,
            "mono": None,
        }
        self.cameras = {
            "front_path": None,
            "front_ok": False,
            "front_mono": None,
            "ground_path": None,
            "ground_ok": False,
            "ground_mono": None,
            "captures": 0,
        }
        self.errors: deque = deque(maxlen=50)
        self.stop = threading.Event()

    def note_error(self, source: str, message: str) -> None:
        with self.lock:
            self.errors.append(
                {
                    "t_mono": round(time.monotonic() - self.t0, 3),
                    "source": source,
                    "message": message,
                }
            )

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self.lock:
            def age(mono):
                return None if mono is None else round(now - mono, 3)

            imu = dict(self.imu)
            lidar = dict(self.lidar)
            gps = dict(self.gps)
            cams = dict(self.cameras)
            imu["age_s"] = age(imu.get("mono"))
            lidar["age_s"] = age(lidar.get("mono"))
            gps["age_s"] = age(gps.get("mono"))
            return {
                "t_mono": round(now - self.t0, 3),
                "t_utc": utc_iso(),
                "imu": imu,
                "lidar": lidar,
                "gps": gps,
                "cameras": cams,
            }


def imu_worker(state: SharedState, hz: float) -> None:
    try:
        i2c = busio.I2C(board.SCL, board.SDA)
        imu = adafruit_bno055.BNO055_I2C(i2c)
        time.sleep(0.3)
    except Exception as exc:
        state.note_error("imu", f"init failed: {exc}")
        return

    filt = HeadingFilter()
    period = 1.0 / max(hz, 1.0)
    while not state.stop.is_set():
        try:
            euler = imu.euler
            raw = None
            if euler is not None and euler[0] is not None:
                value = float(euler[0])
                if math.isfinite(value):
                    raw = value % 360.0
            heading, status = filt.update(raw)
            cal = imu.calibration_status
            with state.lock:
                state.imu = {
                    "heading": heading,
                    "status": status,
                    "euler": list(euler) if euler else None,
                    "cal": list(cal) if cal else None,
                    "mono": time.monotonic(),
                    "jump_rejected": filt.rejected,
                    "accepted": filt.accepted,
                }
        except Exception as exc:
            state.note_error("imu", str(exc))
        state.stop.wait(period)


def lidar_worker(state: SharedState, port: str, baud: int) -> None:
    try:
        ser = serial.Serial(port, baud, timeout=0.05)
        time.sleep(0.2)
        ser.reset_input_buffer()
    except Exception as exc:
        state.note_error("lidar", f"open failed: {exc}")
        return

    buffer = bytearray()
    forward = deque(maxlen=40)
    valid = 0
    invalid = 0

    try:
        while not state.stop.is_set():
            waiting = ser.in_waiting
            chunk = ser.read(waiting or 64)
            if chunk:
                buffer.extend(chunk)

            while len(buffer) >= LIDAR_PACKET_SIZE:
                pos = buffer.find(LIDAR_HEADER)
                if pos < 0:
                    buffer = buffer[-1:]
                    break
                if pos > 0:
                    del buffer[:pos]
                if len(buffer) < LIDAR_PACKET_SIZE:
                    break

                packet = bytes(buffer[:LIDAR_PACKET_SIZE])
                if crc8(packet[:46]) != packet[46]:
                    invalid += 1
                    del buffer[0]
                    continue

                del buffer[:LIDAR_PACKET_SIZE]
                valid += 1

                start_angle = int.from_bytes(packet[4:6], "little") / 100.0
                end_angle = int.from_bytes(packet[42:44], "little") / 100.0
                span = (end_angle - start_angle) % 360.0
                now = time.monotonic()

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
                        forward.append((now, distance_cm))

            # Drop stale forward points (>0.35s)
            cutoff = time.monotonic() - 0.35
            while forward and forward[0][0] < cutoff:
                forward.popleft()

            median = None
            if forward:
                median = statistics.median(d for _, d in forward)

            with state.lock:
                state.lidar = {
                    "forward_cm": median,
                    "valid_packets": valid,
                    "invalid_packets": invalid,
                    "fresh_forward": len(forward),
                    "mono": time.monotonic() if valid else None,
                }
    finally:
        ser.close()


def gps_worker(state: SharedState, port: str, baud: int) -> None:
    try:
        ser = serial.Serial(port, baud, timeout=0.2)
        time.sleep(0.1)
        ser.reset_input_buffer()
    except Exception as exc:
        state.note_error("gps", f"open failed: {exc}")
        return

    count = 0
    try:
        while not state.stop.is_set():
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode("ascii", errors="replace").strip()
            if not line.startswith("$"):
                continue
            count += 1
            with state.lock:
                state.gps = {
                    "nmea": line[:160],
                    "nmea_count": count,
                    "mono": time.monotonic(),
                }
    finally:
        ser.close()


def capture_front(out_path: str, device: str, width: int, height: int) -> tuple[bool, str]:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "v4l2",
        "-video_size",
        f"{width}x{height}",
        "-i",
        device,
        "-frames:v",
        "1",
        out_path,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
    except Exception as exc:
        return False, str(exc)
    if proc.returncode != 0 or not os.path.exists(out_path):
        return False, (proc.stderr or proc.stdout or "ffmpeg failed")[-200:]
    return True, out_path


def capture_ground(out_path: str, width: int, height: int) -> tuple[bool, str]:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    binary = which("rpicam-still") or which("libcamera-still")
    if not binary:
        return False, "rpicam-still missing"
    cmd = [
        binary,
        "-n",
        "-o",
        out_path,
        "--width",
        str(width),
        "--height",
        str(height),
        "-t",
        "400",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except Exception as exc:
        return False, str(exc)
    if proc.returncode != 0 or not os.path.exists(out_path):
        return False, (proc.stderr or proc.stdout or "rpicam failed")[-200:]
    return True, out_path


def camera_worker(
    state: SharedState,
    capture_dir: str,
    period: float,
    front_device: str,
    width: int,
    height: int,
) -> None:
    # Stagger first capture slightly so serial threads start first
    state.stop.wait(0.5)
    idx = 0
    while not state.stop.is_set():
        idx += 1
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        front_path = os.path.join(capture_dir, f"front_{stamp}_{idx:03d}.jpg")
        ground_path = os.path.join(capture_dir, f"ground_{stamp}_{idx:03d}.jpg")

        results: dict[str, tuple[bool, str]] = {}

        def _front() -> None:
            results["front"] = capture_front(front_path, front_device, width, height)

        def _ground() -> None:
            results["ground"] = capture_ground(ground_path, width, height)

        ft = threading.Thread(target=_front)
        gt = threading.Thread(target=_ground)
        ft.start()
        gt.start()
        ft.join()
        gt.join()

        fok, fmsg = results.get("front", (False, "front capture missing"))
        gok, gmsg = results.get("ground", (False, "ground capture missing"))
        if not fok:
            state.note_error("front_cam", fmsg)
        if not gok:
            state.note_error("ground_cam", gmsg)

        with state.lock:
            state.cameras = {
                "front_path": front_path if fok else None,
                "front_ok": fok,
                "front_mono": time.monotonic() if fok else state.cameras.get("front_mono"),
                "ground_path": ground_path if gok else None,
                "ground_ok": gok,
                "ground_mono": time.monotonic() if gok else state.cameras.get("ground_mono"),
                "captures": state.cameras.get("captures", 0) + 1,
            }

        state.stop.wait(max(period, 1.0))


def write_csv_header(fh) -> None:
    fh.write(
        "t_mono,t_utc,heading,imu_status,forward_cm,lidar_valid,gps_nmea_count,"
        "gps_nmea,front_ok,ground_ok,front_path,ground_path\n"
    )


def write_csv_row(fh, snap: dict) -> None:
    imu = snap["imu"]
    lidar = snap["lidar"]
    gps = snap["gps"]
    cams = snap["cameras"]
    nmea = (gps.get("nmea") or "").replace(",", ";")
    fh.write(
        f"{snap['t_mono']},{snap['t_utc']},"
        f"{imu.get('heading')},{imu.get('status')},"
        f"{lidar.get('forward_cm')},{lidar.get('valid_packets')},"
        f"{gps.get('nmea_count')},{nmea},"
        f"{cams.get('front_ok')},{cams.get('ground_ok')},"
        f"{cams.get('front_path') or ''},{cams.get('ground_path') or ''}\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Concurrent five-sensor collector (motors never moved)"
    )
    parser.add_argument("--seconds", type=float, default=20.0)
    parser.add_argument("--hz", type=float, default=5.0, help="JSONL/CSV log rate")
    parser.add_argument("--imu-hz", type=float, default=20.0)
    parser.add_argument("--camera-period", type=float, default=5.0)
    parser.add_argument("--lidar-port", default=LIDAR_PORT_DEFAULT)
    parser.add_argument("--gps-port", default=GPS_PORT_DEFAULT)
    parser.add_argument("--front-device", default="/dev/video1")
    parser.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument(
        "--enable-motors",
        action="store_true",
        help="Rejected: this collector does not move motors",
    )
    args = parser.parse_args()

    if args.enable_motors:
        print("REFUSING: --enable-motors is not supported in collect_five_sensors.py")
        print("Motors stay stopped. Remove the flag to run acquisition-only.")
        return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(args.out_dir, f"collect_{stamp}")
    capture_dir = os.path.join(run_dir, "captures")
    os.makedirs(capture_dir, exist_ok=True)
    jsonl_path = os.path.join(run_dir, "sensors.jsonl")
    csv_path = os.path.join(run_dir, "sensors.csv")
    summary_path = os.path.join(run_dir, "summary.json")

    print("=== checkpoint3 concurrent five-sensor collector ===")
    print("Motors: STOPPED (motion not implemented)")
    print(f"duration={args.seconds}s log_hz={args.hz} camera_period={args.camera_period}s")
    print(f"lidar={args.lidar_port} gps={args.gps_port} front={args.front_device}")
    print(f"out={run_dir}")

    state = SharedState()
    threads = [
        threading.Thread(target=imu_worker, args=(state, args.imu_hz), daemon=True),
        threading.Thread(
            target=lidar_worker, args=(state, args.lidar_port, LIDAR_BAUD), daemon=True
        ),
        threading.Thread(
            target=gps_worker, args=(state, args.gps_port, GPS_BAUD), daemon=True
        ),
        threading.Thread(
            target=camera_worker,
            args=(
                state,
                capture_dir,
                args.camera_period,
                args.front_device,
                args.width,
                args.height,
            ),
            daemon=True,
        ),
    ]
    for t in threads:
        t.start()

    period = 1.0 / max(args.hz, 0.5)
    end = time.monotonic() + args.seconds
    rows = 0

    try:
        with open(jsonl_path, "w", encoding="utf-8") as jfh, open(
            csv_path, "w", encoding="utf-8"
        ) as cfh:
            write_csv_header(cfh)
            while time.monotonic() < end:
                snap = state.snapshot()
                jfh.write(json.dumps(snap, default=str) + "\n")
                write_csv_row(cfh, snap)
                rows += 1
                if rows % max(int(args.hz), 1) == 0:
                    print(
                        f"t={snap['t_mono']:6.2f}s "
                        f"hdg={snap['imu'].get('heading')} "
                        f"fwd={snap['lidar'].get('forward_cm')} "
                        f"gps={snap['gps'].get('nmea_count')} "
                        f"camF={snap['cameras'].get('front_ok')} "
                        f"camG={snap['cameras'].get('ground_ok')}"
                    )
                time.sleep(period)
    finally:
        state.stop.set()
        for t in threads:
            t.join(timeout=2.0)

    final = state.snapshot()
    with state.lock:
        errors = list(state.errors)

    summary = {
        "run_dir": run_dir,
        "jsonl": jsonl_path,
        "csv": csv_path,
        "rows": rows,
        "duration_s": args.seconds,
        "final": final,
        "errors": errors,
        "pass_checks": {
            "imu_heading": final["imu"].get("heading") is not None,
            "lidar_packets": (final["lidar"].get("valid_packets") or 0) > 0,
            "gps_nmea": (final["gps"].get("nmea_count") or 0) > 0,
            "front_camera": bool(final["cameras"].get("front_ok"))
            or bool(final["cameras"].get("front_path")),
            "ground_camera": bool(final["cameras"].get("ground_ok"))
            or bool(final["cameras"].get("ground_path")),
        },
    }
    with open(summary_path, "w", encoding="utf-8") as sfh:
        json.dump(summary, sfh, indent=2, default=str)

    print("--- summary ---")
    print(json.dumps(summary["pass_checks"], indent=2))
    print(f"rows={rows}")
    print(f"jsonl={jsonl_path}")
    print(f"csv={csv_path}")
    print(f"summary={summary_path}")
    if errors:
        print(f"errors={len(errors)} (see summary.json)")

    checks = summary["pass_checks"]
    if all(checks.values()):
        print("PASS: all five sensors produced data during the run")
        return 0

    missing = [k for k, v in checks.items() if not v]
    print("PARTIAL/FAIL missing:", ", ".join(missing))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
