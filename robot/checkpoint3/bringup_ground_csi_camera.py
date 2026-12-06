#!/usr/bin/env python3
"""
Checkpoint 3 — ground CSI camera bring-up (NEW FILE, no motors).

Uses rpicam-still / Picamera2 for the IMX219 CSI module (downward / ground view).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import time


DEFAULT_OUT = "/home/pawvigate/Pawvigate_Tests/checkpoint3/captures/ground_csi.jpg"


def capture_rpicam(out_path: str, width: int, height: int) -> tuple[bool, str]:
    from shutil import which

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    binary = which("rpicam-still") or which("libcamera-still")
    if not binary:
        return False, "rpicam-still/libcamera-still not found"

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
        "800",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    except subprocess.TimeoutExpired:
        return False, "rpicam-still timeout"

    if proc.returncode != 0 or not os.path.exists(out_path):
        err = (proc.stderr or proc.stdout or "")[-500:]
        return False, f"rpicam failed rc={proc.returncode}: {err}"

    return True, f"saved {out_path} ({os.path.getsize(out_path)} bytes via {binary})"


def capture_picamera2(out_path: str, width: int, height: int) -> tuple[bool, str]:
    try:
        from picamera2 import Picamera2  # type: ignore
    except Exception as exc:
        return False, f"picamera2 unavailable: {exc}"

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cam = Picamera2()
    config = cam.create_still_configuration(main={"size": (width, height)})
    cam.configure(config)
    cam.start()
    time.sleep(0.6)
    cam.capture_file(out_path)
    cam.stop()
    cam.close()
    if not os.path.exists(out_path):
        return False, "picamera2 did not write file"
    return True, f"saved {out_path} ({os.path.getsize(out_path)} bytes via picamera2)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Ground CSI camera bring-up (no motors)")
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    print("=== checkpoint3 ground CSI camera bring-up ===")
    print("Motors: NOT USED")
    print("Expected sensor: IMX219 on CSI (unicam /dev/video0)")

    if os.path.exists("/dev/video0"):
        print("/dev/video0: present")
    else:
        print("/dev/video0: MISSING")

    ok, msg = capture_rpicam(args.out, args.width, args.height)
    print("rpicam:", msg)
    if not ok:
        ok, msg = capture_picamera2(args.out, args.width, args.height)
        print("picamera2:", msg)

    if not ok:
        print("FAIL: ground CSI capture failed")
        return 3

    print("PASS:", msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
