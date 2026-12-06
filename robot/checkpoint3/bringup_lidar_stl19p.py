#!/usr/bin/env python3
"""
Checkpoint 3 — LDROBOT STL-19P LiDAR bring-up (NEW FILE, no motors).

Custom 47-byte packet parser (header 0x54 0x2C, CRC8 poly 0x4D).
Does NOT use an RPLIDAR library. Patterns copied from Demo 3/5 into a new file.
"""

from __future__ import annotations

import argparse
import glob
import os
import statistics
import time

import serial


HEADER = b"\x54\x2c"
PACKET_SIZE = 47
DEFAULT_PORT = "/dev/ttyUSB0"
DEFAULT_BAUD = 230400
FORWARD_ANGLE = 270
ANGLE_TOLERANCE = 15
MIN_CONFIDENCE = 20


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


def find_ports() -> list[str]:
    ports = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    return ports


def parse_stream(ser: serial.Serial, seconds: float) -> dict:
    buffer = bytearray()
    valid = 0
    invalid = 0
    forward_dists: list[float] = []
    end = time.monotonic() + seconds

    while time.monotonic() < end:
        waiting = ser.in_waiting
        chunk = ser.read(waiting or 64)
        if chunk:
            buffer.extend(chunk)

        while len(buffer) >= PACKET_SIZE:
            pos = buffer.find(HEADER)
            if pos < 0:
                buffer = buffer[-1:]
                break
            if pos > 0:
                del buffer[:pos]
            if len(buffer) < PACKET_SIZE:
                break

            packet = bytes(buffer[:PACKET_SIZE])
            if crc8(packet[:46]) != packet[46]:
                invalid += 1
                del buffer[0]
                continue

            del buffer[:PACKET_SIZE]
            valid += 1

            start_angle = int.from_bytes(packet[4:6], "little") / 100.0
            end_angle = int.from_bytes(packet[42:44], "little") / 100.0
            span = (end_angle - start_angle) % 360.0

            for i in range(12):
                offset = 6 + i * 3
                angle = (start_angle + span * i / 11.0) % 360.0
                distance_cm = int.from_bytes(packet[offset : offset + 2], "little") / 10.0
                confidence = packet[offset + 2]
                diff = ((angle - FORWARD_ANGLE + 180.0) % 360.0) - 180.0
                if (
                    abs(diff) <= ANGLE_TOLERANCE
                    and 5.0 <= distance_cm <= 1200.0
                    and confidence >= MIN_CONFIDENCE
                ):
                    forward_dists.append(distance_cm)

    return {
        "valid_packets": valid,
        "invalid_packets": invalid,
        "forward_samples": len(forward_dists),
        "forward_median_cm": (
            statistics.median(forward_dists) if forward_dists else None
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="STL-19P LiDAR bring-up (custom protocol, motors unused)"
    )
    parser.add_argument("--port", default=DEFAULT_PORT)
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    parser.add_argument("--seconds", type=float, default=5.0)
    args = parser.parse_args()

    print("=== checkpoint3 LiDAR bring-up (STL-19P) ===")
    print("Motors: NOT USED")
    print("Protocol: custom 47-byte packets (NOT RPLIDAR lib)")

    present = find_ports()
    print("Serial candidates:", present if present else "(none)")

    port = args.port
    if not os.path.exists(port):
        if present:
            port = present[0]
            print(f"Requested port missing; trying {port}")
        else:
            print(f"FAIL: no serial device (expected {args.port})")
            print("BLOCKER: plug LiDAR (and powered USB hub if used); re-check lsusb /dev/ttyUSB*")
            return 2

    try:
        ser = serial.Serial(port, args.baud, timeout=0.05)
    except serial.SerialException as exc:
        print("FAIL: open serial:", exc)
        return 3

    time.sleep(0.3)
    ser.reset_input_buffer()
    print(f"Opened {port} @ {args.baud}")

    try:
        stats = parse_stream(ser, args.seconds)
    finally:
        ser.close()

    print("--- summary ---")
    for key, value in stats.items():
        print(f"{key}: {value}")

    if stats["valid_packets"] <= 0:
        print("FAIL: no valid STL-19P packets")
        return 4

    print("PASS: valid LiDAR packets received")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
