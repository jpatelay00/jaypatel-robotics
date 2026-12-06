#!/usr/bin/env python3
"""
Checkpoint 3 — pavement vs grass pathway recognition (NEW FILE).

Classical HSV classification on the ground CSI camera (IMX219).
No heavy ML models. Motors are never moved.

Uses system packages (Pillow + NumPy). Prefer:
  python3 pathway_recognize.py --capture
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from datetime import datetime
from shutil import which

import numpy as np
from PIL import Image, ImageDraw


DEFAULT_CAPTURE_DIR = "/home/pawvigate/Pawvigate_Tests/checkpoint3/captures/pathway"
DEFAULT_WIDTH = 640
DEFAULT_HEIGHT = 480

# HSV ranges (H in degrees 0-360, S/V in 0-255) tuned for outdoor sidewalk + grass.
# Grass: green hues with enough chroma.
GRASS_H_MIN, GRASS_H_MAX = 55.0, 170.0
GRASS_S_MIN, GRASS_V_MIN = 40, 30

# Pavement: low saturation (gray/concrete/asphalt), not too dark/bright.
PAVE_S_MAX = 55
PAVE_V_MIN, PAVE_V_MAX = 35, 230


def rgb_to_hsv_arrays(rgb: np.ndarray):
    """rgb uint8 HxWx3 -> H(0-360), S(0-255), V(0-255) float arrays."""
    rgb_f = rgb.astype(np.float32) / 255.0
    r, g, b = rgb_f[..., 0], rgb_f[..., 1], rgb_f[..., 2]
    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    v = maxc
    delta = maxc - minc

    s = np.zeros_like(maxc)
    nz = maxc > 1e-6
    s[nz] = delta[nz] / maxc[nz]

    h = np.zeros_like(maxc)
    mask = delta > 1e-6
    # Avoid divide by zero
    rc = np.zeros_like(maxc)
    gc = np.zeros_like(maxc)
    bc = np.zeros_like(maxc)
    rc[mask] = (maxc[mask] - r[mask]) / delta[mask]
    gc[mask] = (maxc[mask] - g[mask]) / delta[mask]
    bc[mask] = (maxc[mask] - b[mask]) / delta[mask]

    rmax = mask & (r == maxc)
    gmax = mask & (g == maxc)
    bmax = mask & (b == maxc)
    h[rmax] = bc[rmax] - gc[rmax]
    h[gmax] = 2.0 + rc[gmax] - bc[gmax]
    h[bmax] = 4.0 + gc[bmax] - rc[bmax]
    h = (h / 6.0) % 1.0
    h = h * 360.0
    s = s * 255.0
    v = v * 255.0
    return h, s, v


def classify_hsv(h, s, v):
    grass = (
        (h >= GRASS_H_MIN)
        & (h <= GRASS_H_MAX)
        & (s >= GRASS_S_MIN)
        & (v >= GRASS_V_MIN)
    )
    pavement = (~grass) & (s <= PAVE_S_MAX) & (v >= PAVE_V_MIN) & (v <= PAVE_V_MAX)
    other = ~(grass | pavement)
    return grass, pavement, other


def capture_ground(out_path: str, width: int, height: int) -> str:
    binary = which("rpicam-still") or which("libcamera-still")
    if not binary:
        raise RuntimeError("rpicam-still / libcamera-still not found")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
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
        "600",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError((proc.stderr or proc.stdout or "capture failed")[-400:])
    return out_path


def region_stats(mask: np.ndarray) -> float:
    return float(mask.mean() * 100.0) if mask.size else 0.0


def make_synthetic_boundary(width: int = 640, height: int = 480) -> np.ndarray:
    """Left half gray pavement, right half green grass — for offline self-test."""
    rgb = np.zeros((height, width, 3), dtype=np.uint8)
    mid = width // 2
    # Pavement (low sat gray)
    rgb[:, :mid] = (140, 140, 145)
    # Add slight noise
    noise = np.random.randint(-8, 9, size=rgb[:, :mid].shape, dtype=np.int16)
    rgb[:, :mid] = np.clip(rgb[:, :mid].astype(np.int16) + noise, 0, 255).astype(np.uint8)
    # Grass
    rgb[:, mid:] = (45, 140, 55)
    noise_g = np.random.randint(-12, 13, size=rgb[:, mid:].shape, dtype=np.int16)
    rgb[:, mid:] = np.clip(rgb[:, mid:].astype(np.int16) + noise_g, 0, 255).astype(
        np.uint8
    )
    return rgb


def analyze_image(rgb: np.ndarray) -> dict:
    h, s, v = rgb_to_hsv_arrays(rgb)
    grass, pavement, other = classify_hsv(h, s, v)

    height, width = rgb.shape[:2]
    # Bottom 45% is most relevant for downward ground cam
    y0 = int(height * 0.55)
    roi_g = grass[y0:, :]
    roi_p = pavement[y0:, :]
    roi_o = other[y0:, :]
    roi_v = v[y0:, :]
    roi_rgb = rgb[y0:, :].astype(np.float32)

    mid = width // 2
    left = slice(0, mid)
    right = slice(mid, width)

    left_grass = region_stats(roi_g[:, left])
    right_grass = region_stats(roi_g[:, right])
    left_pave = region_stats(roi_p[:, left])
    right_pave = region_stats(roi_p[:, right])

    # Column-wise pavement dominance in ROI for a simple boundary x
    pave_cols = roi_p.mean(axis=0)
    grass_cols = roi_g.mean(axis=0)
    grass_over = grass_cols > (pave_cols + 0.08)
    boundary_x = None
    boundary_side = "unknown"
    if grass_over.any() and pavement.any():
        idxs = np.where(grass_over)[0]
        # Transition near pavement/grass switch (closest to mid among grass-dominant cols)
        boundary_x = int(idxs[np.argmin(np.abs(idxs - mid))])
        # Refine: first column from left where grass dominates if left is pavement
        if left_pave >= left_grass and right_grass >= right_pave:
            transitions = np.where(np.diff(grass_over.astype(np.int8)) == 1)[0]
            if len(transitions):
                boundary_x = int(transitions[0])
            boundary_side = "right"
        elif right_pave >= right_grass and left_grass >= left_pave:
            transitions = np.where(np.diff(grass_over.astype(np.int8)) == -1)[0]
            if len(transitions):
                boundary_x = int(transitions[-1])
            boundary_side = "left"
        else:
            boundary_side = "left" if boundary_x < mid else "right"

    g_pct = region_stats(roi_g)
    p_pct = region_stats(roi_p)
    o_pct = region_stats(roi_o)

    mean_v = float(roi_v.mean())
    std_rgb = float(roi_rgb.std())
    quality = "ok"
    split_boundary = (
        (left_pave >= 40 and right_grass >= 40)
        or (right_pave >= 40 and left_grass >= 40)
        or (
            (abs(left_grass - right_grass) >= 12 or abs(left_pave - right_pave) >= 12)
            and (g_pct >= 15 and p_pct >= 15)
        )
    )
    # Dark brown blocked/covered lens: mean_v can be ~60 with low variance
    if (mean_v < 40 and std_rgb < 25) or (mean_v < 70 and std_rgb < 22 and o_pct > 90):
        quality = "low_light_or_blocked"
        label = "unusable"
    elif split_boundary:
        label = "boundary"
    elif p_pct >= 45 and p_pct >= g_pct:
        label = "pavement"
    elif g_pct >= 35 and g_pct > p_pct:
        label = "grass"
    else:
        label = "mixed/uncertain"

    return {
        "label": label,
        "quality": quality,
        "roi": {
            "grass_pct": round(g_pct, 1),
            "pavement_pct": round(p_pct, 1),
            "other_pct": round(o_pct, 1),
            "left_grass_pct": round(left_grass, 1),
            "right_grass_pct": round(right_grass, 1),
            "left_pavement_pct": round(left_pave, 1),
            "right_pavement_pct": round(right_pave, 1),
            "mean_v": round(mean_v, 1),
            "std_rgb": round(std_rgb, 1),
        },
        "boundary_x": boundary_x,
        "boundary_side": boundary_side,
        "masks": {
            "grass": grass,
            "pavement": pavement,
            "other": other,
            "roi_y0": y0,
        },
    }


def annotate(rgb: np.ndarray, result: dict) -> Image.Image:
    grass = result["masks"]["grass"]
    pavement = result["masks"]["pavement"]
    other = result["masks"]["other"]
    y0 = result["masks"]["roi_y0"]

    overlay = rgb.astype(np.float32).copy()
    # Tint: grass green, pavement blue-gray, other red-ish
    overlay[grass] = overlay[grass] * 0.45 + np.array([40, 200, 40], dtype=np.float32) * 0.55
    overlay[pavement] = (
        overlay[pavement] * 0.45 + np.array([80, 120, 220], dtype=np.float32) * 0.55
    )
    overlay[other] = overlay[other] * 0.55 + np.array([200, 60, 60], dtype=np.float32) * 0.45
    out = np.clip(overlay, 0, 255).astype(np.uint8)
    img = Image.fromarray(out, mode="RGB")
    draw = ImageDraw.Draw(img)

    w, h = img.size
    # ROI line
    draw.line([(0, y0), (w, y0)], fill=(255, 255, 0), width=2)
    # Center line
    draw.line([(w // 2, y0), (w // 2, h)], fill=(255, 255, 255), width=1)
    if result["boundary_x"] is not None:
        bx = result["boundary_x"]
        draw.line([(bx, y0), (bx, h)], fill=(0, 255, 255), width=3)

    roi = result["roi"]
    lines = [
        f"label: {result['label']}  quality: {result.get('quality', 'ok')}",
        f"grass {roi['grass_pct']}%  pave {roi['pavement_pct']}%  other {roi['other_pct']}%",
        f"L g/p {roi['left_grass_pct']}/{roi['left_pavement_pct']}  "
        f"R g/p {roi['right_grass_pct']}/{roi['right_pavement_pct']}",
        f"boundary: {result['boundary_side']} x={result['boundary_x']}",
    ]
    y = 8
    for line in lines:
        draw.rectangle([6, y - 2, 6 + 8 * len(line), y + 14], fill=(0, 0, 0))
        draw.text((8, y), line, fill=(255, 255, 255))
        y += 16

    # Legend
    draw.rectangle([w - 130, 8, w - 8, 70], fill=(0, 0, 0))
    draw.text((w - 122, 12), "green=grass", fill=(80, 220, 80))
    draw.text((w - 122, 28), "blue=pavement", fill=(120, 160, 255))
    draw.text((w - 122, 44), "cyan=boundary", fill=(0, 255, 255))
    return img


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pavement vs grass recognition from ground CSI (no motors)"
    )
    parser.add_argument("--image", default=None, help="Existing RGB image path")
    parser.add_argument(
        "--capture",
        action="store_true",
        help="Capture a fresh still with rpicam-still",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="Run synthetic pavement|grass image (no camera)",
    )
    parser.add_argument("--out-dir", default=DEFAULT_CAPTURE_DIR)
    parser.add_argument("--width", type=int, default=DEFAULT_WIDTH)
    parser.add_argument("--height", type=int, default=DEFAULT_HEIGHT)
    args = parser.parse_args()

    print("=== checkpoint3 pathway recognition (HSV) ===")
    print("Motors: NOT USED")

    os.makedirs(args.out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if args.selftest:
        rgb = make_synthetic_boundary(args.width, args.height)
        image_path = os.path.join(args.out_dir, f"synthetic_raw_{stamp}.jpg")
        Image.fromarray(rgb, mode="RGB").save(image_path, quality=90)
        print(f"Synthetic source -> {image_path}")
    elif args.image is not None:
        image_path = args.image
        if not os.path.exists(image_path):
            print(f"FAIL: image not found: {image_path}")
            return 2
        rgb = np.asarray(Image.open(image_path).convert("RGB"))
    else:
        # Default: live capture (also if --capture)
        image_path = os.path.join(args.out_dir, f"ground_raw_{stamp}.jpg")
        print(f"Capturing ground CSI -> {image_path}")
        capture_ground(image_path, args.width, args.height)
        rgb = np.asarray(Image.open(image_path).convert("RGB"))

    result = analyze_image(rgb)
    annotated = annotate(rgb, result)

    ann_path = os.path.join(args.out_dir, f"pathway_annotated_{stamp}.jpg")
    json_path = os.path.join(args.out_dir, f"pathway_result_{stamp}.json")
    annotated.save(ann_path, quality=90)

    serializable = {
        "source_image": image_path,
        "annotated_image": ann_path,
        "label": result["label"],
        "quality": result.get("quality"),
        "roi": result["roi"],
        "boundary_x": result["boundary_x"],
        "boundary_side": result["boundary_side"],
        "method": "classical_hsv",
        "selftest": bool(args.selftest),
        "notes": (
            "Live indoor CSI may be dark/blocked -> label unusable. "
            "Use --selftest to verify the classifier; retune outdoors on real sidewalk."
        ),
        "timestamp": stamp,
    }
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(serializable, fh, indent=2)

    print(f"label={result['label']} quality={result.get('quality')}")
    print(f"roi={result['roi']}")
    print(f"boundary_side={result['boundary_side']} boundary_x={result['boundary_x']}")
    print(f"annotated={ann_path}")
    print(f"json={json_path}")

    if args.selftest:
        ok = result["label"] in ("boundary", "grass", "pavement") and (
            result["roi"]["grass_pct"] > 20 and result["roi"]["pavement_pct"] > 20
        )
        if ok:
            print("PASS: selftest saw pavement+grass split")
            return 0
        print("FAIL: selftest did not separate pavement/grass")
        return 1

    print("PASS: wrote annotated pathway output")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
