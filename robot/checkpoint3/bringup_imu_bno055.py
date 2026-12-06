#!/usr/bin/env python3
"""
Checkpoint 3 — BNO055 IMU bring-up (NEW FILE, motors never moved).

Copies Demo 5 heading-filter ideas (reject large jumps) into a standalone
read-only check. Does not import or modify existing demo scripts.
"""

from __future__ import annotations

import argparse
import math
import time

import adafruit_bno055
import board
import busio


MAX_HEADING_STEP = 20.0  # Demo 5 used this; ~112° glitches are rejected


def angle_difference(start: float, end: float) -> float:
    return (end - start + 180.0) % 360.0 - 180.0


def get_raw_heading(imu: adafruit_bno055.BNO055_I2C):
    try:
        euler = imu.euler
        if euler is None or euler[0] is None:
            return None
        value = float(euler[0])
        if not math.isfinite(value):
            return None
        return value % 360.0
    except (OSError, RuntimeError, ValueError):
        return None


class HeadingFilter:
    def __init__(self) -> None:
        self.last = None
        self.rejected = 0
        self.accepted = 0

    def read(self, imu: adafruit_bno055.BNO055_I2C):
        raw = get_raw_heading(imu)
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


def main() -> int:
    parser = argparse.ArgumentParser(description="BNO055 IMU bring-up (no motors)")
    parser.add_argument("--seconds", type=float, default=8.0)
    parser.add_argument("--hz", type=float, default=10.0)
    args = parser.parse_args()

    print("=== checkpoint3 IMU bring-up (BNO055) ===")
    print("Motors: NOT USED")

    i2c = busio.I2C(board.SCL, board.SDA)
    while not i2c.try_lock():
        pass
    try:
        addrs = [hex(a) for a in i2c.scan()]
    finally:
        i2c.unlock()
    print("I2C addresses:", ", ".join(addrs) if addrs else "(none)")

    if "0x28" not in addrs and "0x29" not in addrs:
        print("FAIL: BNO055 address 0x28/0x29 not on bus")
        return 2

    imu = adafruit_bno055.BNO055_I2C(i2c)
    time.sleep(0.5)

    print("temperature:", imu.temperature)
    print("calibration (sys,gyro,accel,mag):", imu.calibration_status)
    print("mode:", imu.mode)

    filt = HeadingFilter()
    period = 1.0 / max(args.hz, 0.1)
    end = time.monotonic() + args.seconds
    samples = 0
    non_null = 0

    while time.monotonic() < end:
        heading, status = filt.read(imu)
        euler = imu.euler
        samples += 1
        if heading is not None:
            non_null += 1
        print(
            f"t={samples:03d} heading={heading} status={status} "
            f"euler={euler} cal={imu.calibration_status}"
        )
        time.sleep(period)

    print("--- summary ---")
    print(f"samples={samples} non_null_heading={non_null}")
    print(f"accepted={filt.accepted} jump_rejected={filt.rejected}")

    # Treat presence + readable euler tuple as pass even if all zeros
    # (sensor may need motion/calibration outdoors).
    if non_null == 0:
        print("FAIL: no valid heading samples")
        return 3

    if filt.accepted == 0:
        print("FAIL: heading filter never accepted a sample")
        return 4

    print("PASS: BNO055 responding (review calibration / non-zero motion outdoors)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
