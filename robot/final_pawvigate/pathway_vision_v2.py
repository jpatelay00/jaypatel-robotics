
import cv2
import numpy as np
import argparse
import csv
from pathlib import Path


def percentage(mask):
    return float(np.count_nonzero(mask) / mask.size * 100)


def analyze_pathway(image):

    # Preserve the original aspect ratio.
    h, w = image.shape[:2]
    scale = 320 / w

    frame = cv2.resize(
        image, (320, int(h * scale))
    )

    height, width = frame.shape[:2]

    roi_start = int(height * 0.25)
    roi = frame[roi_start:].copy()

    rh, rw = roi.shape[:2]

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hue, sat, val = cv2.split(hsv)

    gray = cv2.cvtColor(
        roi, cv2.COLOR_BGR2GRAY
    ).astype(np.float32)

    mean = cv2.blur(gray, (9, 9))
    mean_sq = cv2.blur(gray ** 2, (9, 9))

    texture = np.sqrt(
        np.maximum(mean_sq - mean ** 2, 0)
    )

    # Detect green and brown vegetation.
    green = (
        (hue >= 30) &
        (hue <= 95) &
        (sat >= 45)
    )

    brown = (
        (hue >= 5) &
        (hue <= 35) &
        (sat >= 65)
    )

    vegetation = (
        (green | brown).astype(np.uint8) * 255
    )

    # Remove small vegetation detections.
    count, labels, stats, _ = (
        cv2.connectedComponentsWithStats(
            vegetation
        )
    )

    large_vegetation = np.zeros_like(vegetation)

    for label in range(1, count):
        area = stats[label, cv2.CC_STAT_AREA]

        if area >= rh * rw * 0.012:
            large_vegetation[labels == label] = 255

    # Detect possible pavement.
    pavement = (
        (sat <= 75) &
        (val >= 40) &
        (texture <= 35) &
        (large_vegetation == 0)
    ).astype(np.uint8) * 255

    pavement = cv2.morphologyEx(
        pavement,
        cv2.MORPH_OPEN,
        np.ones((3, 3), np.uint8)
    )

    # Bridge small expansion joints and gaps.
    pavement = cv2.morphologyEx(
        pavement,
        cv2.MORPH_CLOSE,
        np.ones((13, 7), np.uint8)
    )

    pavement[large_vegetation > 0] = 0

    # Analyze the near and forward regions.
    near = pavement[int(rh * 0.65):]
    ahead = pavement[:int(rh * 0.65)]

    coverage = percentage(pavement)
    near_coverage = percentage(near)
    ahead_coverage = percentage(ahead)

    left_grass = percentage(
        large_vegetation[:, :rw // 3]
    )

    right_grass = percentage(
        large_vegetation[:, 2 * rw // 3:]
    )

    center_grass = percentage(
        large_vegetation[
            :, rw // 3:2 * rw // 3
        ]
    )

    center_pavement = percentage(
        pavement[:, rw // 3:2 * rw // 3]
    )

    # Estimate visible pavement boundaries.
    boundaries = []

    for fraction in (0.2, 0.4, 0.6, 0.8):

        y = int(rh * fraction)

        pixels = np.where(pavement[y] > 0)[0]

        if len(pixels) < rw * 0.20:
            continue

        groups = np.split(
            pixels,
            np.where(np.diff(pixels) > 1)[0] + 1
        )

        group = max(groups, key=len)

        if len(group) < rw * 0.20:
            continue

        left = int(group[0])
        right = int(group[-1])

        if left > 5 and right < rw - 6:

            # Require vegetation evidence outside
            # both estimated pavement boundaries.
            left_support = percentage(
                large_vegetation[y:y+1, :left]
            )

            right_support = percentage(
                large_vegetation[y:y+1, right+1:]
            )

            if left_support >= 20 and right_support >= 20:
                center = (left + right) / 2
                boundaries.append(
                    (y, left, right, center)
                )

    decision = "STOP"
    reason = "UNCERTAIN SURFACE"
    error = None

    # These are offline navigation suggestions,
    # not permission to activate motors.
    if (
        near_coverage >= 45 and
        ahead_coverage >= 40 and
        center_grass < 15
    ):

        if len(boundaries) >= 2:

            center = np.mean(
                [b[3] for b in boundaries]
            )

            error = float(
                (center - rw / 2) / (rw / 2) * 100
            )

            reason = "TWO BOUNDARIES"

            if error < -8:
                decision = "LEFT_CANDIDATE"

            elif error > 8:
                decision = "RIGHT_CANDIDATE"

            else:
                decision = "HOLD_CANDIDATE"

        elif (
            left_grass >= 25 and
            right_grass < 10 and
            center_pavement >= 65
        ):

            decision = "RIGHT_CANDIDATE"
            reason = "LEFT VEGETATION"

        elif (
            right_grass >= 25 and
            left_grass < 10 and
            center_pavement >= 65
        ):

            decision = "LEFT_CANDIDATE"
            reason = "RIGHT VEGETATION"

        elif (
            near_coverage >= 80 and
            ahead_coverage >= 70 and
            center_pavement >= 85 and
            left_grass < 10 and
            right_grass < 10
        ):

            decision = "HOLD_CANDIDATE"
            reason = "OPEN PAVEMENT"

    # Annotate the recognition results.
    annotated = frame.copy()
    overlay = roi.copy()

    overlay[pavement > 0] = (0, 200, 0)
    overlay[large_vegetation > 0] = (0, 0, 200)

    annotated[roi_start:] = cv2.addWeighted(
        roi, 0.65, overlay, 0.35, 0
    )

    cv2.line(
        annotated,
        (rw // 2, roi_start),
        (rw // 2, height - 1),
        (255, 255, 255), 1
    )

    for y, left, right, center in boundaries:

        y += roi_start

        cv2.circle(
            annotated, (left, y),
            4, (0, 255, 255), -1
        )

        cv2.circle(
            annotated, (right, y),
            4, (0, 255, 255), -1
        )

        cv2.circle(
            annotated, (int(center), y),
            4, (255, 0, 0), -1
        )

    # Put telemetry above the image so that
    # the original scene is not obscured.
    header = np.zeros(
        (80, width, 3), dtype=np.uint8
    )

    lines = [
        f"Pavement: {coverage:.1f}%",
        f"Near: {near_coverage:.1f}% Ahead: {ahead_coverage:.1f}%",
        decision,
        reason
    ]

    for i, line in enumerate(lines):

        cv2.putText(
            header, line,
            (6, 16 + i * 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.43,
            (255, 255, 255), 1
        )

    annotated = np.vstack(
        (header, annotated)
    )

    return {
        "coverage": coverage,
        "near": near_coverage,
        "ahead": ahead_coverage,
        "left_grass": left_grass,
        "right_grass": right_grass,
        "center_grass": center_grass,
        "center_error": error,
        "decision": decision,
        "reason": reason,
        "annotated": annotated
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        default="pathway_dataset/reference"
    )

    parser.add_argument(
        "--output",
        default="pathway_dataset/results_v2"
    )

    args = parser.parse_args()

    source = Path(args.input)
    destination = Path(args.output)

    destination.mkdir(
        parents=True, exist_ok=True
    )

    if source.is_file():
        images = [source]
    else:
        images = sorted(
            p for p in source.iterdir()
            if p.suffix.lower() in
            (".jpg", ".jpeg", ".png")
        )

    print("=" * 65)
    print("PAWVIGATE | PATHWAY VISION V2")
    print("OFFLINE ANALYSIS | MOTORS NOT USED")
    print("=" * 65)

    totals = {}
    rows = []

    for path in images:

        image = cv2.imread(str(path))

        if image is None:
            print(path.name, "READ FAILED")
            continue

        result = analyze_pathway(image)

        decision = result["decision"]

        totals[decision] = (
            totals.get(decision, 0) + 1
        )

        print(
            f"{path.name:10} | "
            f"Pav: {result['coverage']:5.1f}% | "
            f"L: {result['left_grass']:5.1f}% | "
            f"R: {result['right_grass']:5.1f}% | "
            f"{decision}"
        )

        output = destination / (
            path.stem + "_annotated.jpg"
        )

        cv2.imwrite(
            str(output), result["annotated"]
        )

        row = {
            k: v for k, v in result.items()
            if k != "annotated"
        }

        row["filename"] = path.name
        rows.append(row)

    if rows:

        with open(
            destination / "summary.csv",
            "w", newline=""
        ) as file:

            writer = csv.DictWriter(
                file, fieldnames=rows[0].keys()
            )

            writer.writeheader()
            writer.writerows(rows)

    print("=" * 65)
    print("SUMMARY")

    for decision, count in totals.items():
        print(f"{decision}: {count}")

    print("Images processed:", len(rows))
    print("Results saved:", destination)
    print("Motors: NOT USED")


if __name__ == "__main__":
    main()

