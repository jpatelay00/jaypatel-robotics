#!/usr/bin/env python3
"""
Checkpoint 3 — USB GNSS / GPS bring-up (NEW FILE, no motors).

Looks for USB serial GNSS devices and prints NMEA sentences if present.
Defaults to dry discovery; never touches motors.
"""

from __future__ import annotations

import argparse
import glob
import os
import time

import serial


NMEA_HINTS = ("$GNGGA", "$GPGGA", "$GNRMC", "$GPRMC", "$GNGLL", "$GPGLL")


def candidate_ports(explicit: str | None) -> list[str]:
    ports: list[str] = []
    if explicit:
        ports.append(explicit)
    ports.extend(sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*")))
    # Deduplicate while preserving order
    seen = set()
    out = []
    for p in ports:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def sniff_port(port: str, baud: int, seconds: float) -> dict:
    result = {
        "port": port,
        "opened": False,
        "lines": 0,
        "nmea_hits": 0,
        "sample": None,
        "error": None,
    }
    try:
        ser = serial.Serial(port, baud, timeout=0.2)
    except serial.SerialException as exc:
        result["error"] = str(exc)
        return result

    result["opened"] = True
    end = time.monotonic() + seconds
    try:
        ser.reset_input_buffer()
        while time.monotonic() < end:
            raw = ser.readline()
            if not raw:
                continue
            try:
                line = raw.decode("ascii", errors="replace").strip()
            except Exception:
                continue
            if not line:
                continue
            result["lines"] += 1
            if any(line.startswith(h) for h in NMEA_HINTS) or line.startswith("$"):
                result["nmea_hits"] += 1
                if result["sample"] is None:
                    result["sample"] = line[:120]
    finally:
        ser.close()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="GPS/GNSS bring-up (no motors)")
    parser.add_argument("--port", default=None, help="Optional explicit serial port")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--seconds", type=float, default=5.0)
    args = parser.parse_args()

    print("=== checkpoint3 GPS bring-up ===")
    print("Motors: NOT USED")

    ports = candidate_ports(args.port)
    print("Serial candidates:", ports if ports else "(none)")

    by_id = "/dev/serial/by-id"
    if os.path.isdir(by_id):
        print("by-id:", os.listdir(by_id))
    else:
        print("by-id: (missing)")

    if not ports:
        print("FAIL: no /dev/ttyUSB* or /dev/ttyACM* — GPS USB dongle not detected")
        print("BLOCKER: connect GNSS receiver (often via powered hub); confirm with lsusb")
        return 2

    any_nmea = False
    for port in ports:
        print(f"-- sniffing {port} @ {args.baud} for {args.seconds}s --")
        info = sniff_port(port, args.baud, args.seconds)
        print(info)
        if info["nmea_hits"] > 0:
            any_nmea = True

    if not any_nmea:
        print("FAIL: serial port(s) present but no NMEA sentences seen")
        print("HINT: try --baud 115200 or another port; ensure outdoor sky view for fix later")
        return 3

    print("PASS: NMEA-like data observed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
