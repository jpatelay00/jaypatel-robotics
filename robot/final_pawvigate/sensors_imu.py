"""BNO055 heading helpers with Demo 5–style jump rejection (NEW module)."""

from __future__ import annotations

import math
import time

import adafruit_bno055
import board
import busio

MAX_HEADING_STEP = 20.0
MAX_BAD_HEADING_SAMPLES = 3
MAX_HEADING_STALE_SECONDS = 0.5


def angle_difference(start: float, end: float) -> float:
    return (end - start + 180.0) % 360.0 - 180.0


class HeadingFilter:
    def __init__(self, imu: adafruit_bno055.BNO055_I2C) -> None:
        self.imu = imu
        self.last = None
        self.last_good_time = None
        self.bad_count = 0
        self.rejected = 0

    def get_raw(self):
        try:
            euler = self.imu.euler
            if euler is None or euler[0] is None:
                return None
            value = float(euler[0])
            if not math.isfinite(value):
                return None
            return value % 360.0
        except (OSError, RuntimeError, ValueError):
            return None

    def read(self):
        raw = self.get_raw()
        now = time.monotonic()

        if raw is None:
            self.bad_count += 1
            return self._fallback(now)

        if self.last is None:
            self.last = raw
            self.last_good_time = now
            self.bad_count = 0
            return raw

        jump = abs(angle_difference(self.last, raw))
        if jump > MAX_HEADING_STEP:
            self.bad_count += 1
            self.rejected += 1
            return self._fallback(now)

        self.last = raw
        self.last_good_time = now
        self.bad_count = 0
        return raw

    def _fallback(self, now):
        if self.last is None:
            return None
        if self.bad_count >= MAX_BAD_HEADING_SAMPLES:
            return None
        if (
            self.last_good_time is not None
            and now - self.last_good_time > MAX_HEADING_STALE_SECONDS
        ):
            return None
        return self.last


def open_imu() -> tuple[adafruit_bno055.BNO055_I2C, HeadingFilter]:
    i2c = busio.I2C(board.SCL, board.SDA)
    imu = adafruit_bno055.BNO055_I2C(i2c)
    time.sleep(0.3)
    return imu, HeadingFilter(imu)
