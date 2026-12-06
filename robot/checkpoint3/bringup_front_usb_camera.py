#!/usr/bin/env python3
"""
Checkpoint 3 — front USB camera bring-up (NEW FILE, no motors).

Captures one JPEG via OpenCV/V4L2 or ffmpeg fallback from /dev/video1 by default
(USB UVC camera). CSI ground camera is a separate script.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time


DEFAULT_DEVICE = "/dev/video1"
DEFAULT_OUT = "/home/pawvigate/Pawvigate_Tests/checkpoint3/captures/front_usb.jpg"


def capture_opencv(device: str, out_path: str, width: int, height: int) -> tuple[bool, str]:
    try:
        import cv2  # type: ignore
    except Exception as exc:
        return False, f"cv2 unavailable: {exc}"

    # V4L2 index from /dev/videoN
    if device.startswith("/dev/video"):
        index = int(device.replace("/dev/video", ""))
    else:
        index = 0

    cap = cv2.VideoCapture(index, cv2.CAP_V4L2)
    if not cap.isOpened():
        return False, f"cannot open {device} via OpenCV"

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    # Warm-up frames
    frame = None
    for _ in range(8):
        ok, frame = cap.read()
        if ok and frame is not None:
            break
        time.sleep(0.05)
    cap.release()

    if frame is None:
        return False, "no frame from USB camera"

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if not cv2.imwrite(out_path, frame):
        return False, "imwrite failed"
    h, w = frame.shape[:2]
    return True, f"saved {out_path} ({w}x{h})"


def capture_ffmpeg(device: str, out_path: str, width: int, height: int) -> tuple[bool, str]:
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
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
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=20, check=False
        )
    except FileNotFoundError:
        return False, "ffmpeg not found"
    except subprocess.TimeoutExpired:
        return False, "ffmpeg timeout"

    if proc.returncode != 0 or not os.path.exists(out_path):
        err = (proc.stderr or proc.stdout or "")[-400:]
        return False, f"ffmpeg failed: {err}"
    size = os.path.getsize(out_path)
    return True, f"saved {out_path} ({size} bytes via ffmpeg)"


def main() -> int:
    parser = argparse.ArgumentParser(description="Front USB camera bring-up (no motors)")
    parser.add_argument("--device", default=DEFAULT_DEVICE)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    print("=== checkpoint3 front USB camera bring-up ===")
    print("Motors: NOT USED")
    print("device:", args.device)

    if not os.path.exists(args.device):
        print(f"FAIL: {args.device} missing")
        return 2

    ok, msg = capture_opencv(args.device, args.out, args.width, args.height)
    print("opencv:", msg)
    if not ok:
        ok, msg = capture_ffmpeg(args.device, args.out, args.width, args.height)
        print("ffmpeg:", msg)

    if not ok:
        print("FAIL: could not capture from front USB camera")
        return 3

    print("PASS:", msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
