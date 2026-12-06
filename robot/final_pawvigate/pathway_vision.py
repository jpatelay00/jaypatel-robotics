
import cv2
import numpy as np
import argparse
from pathlib import Path


def analyze_pathway(image):
    frame = cv2.resize(image, (320, 240))
    height, width = frame.shape[:2]

    # Focus on the lower portion of the image.
    roi_start = int(height * 0.40)
    roi = frame[roi_start:, :]

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    hue, saturation, brightness = cv2.split(hsv)

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)

    # Estimate local surface texture.
    gray_float = gray.astype(np.float32)
    mean = cv2.blur(gray_float, (9, 9))
    mean_squared = cv2.blur(gray_float ** 2, (9, 9))

    texture = np.sqrt(
        np.maximum(mean_squared - mean ** 2, 0)
    )

    # Preliminary vegetation classification.
    green = (
        (hue >= 30) &
        (hue <= 95) &
        (saturation >= 45)
    )

    brown = (
        (hue >= 5) &
        (hue <= 35) &
        (saturation >= 65)
    )

    vegetation = green | brown

    # Preliminary pavement classification.
    pavement = (
        (saturation <= 65) &
        (brightness >= 45) &
        (texture <= 28) &
        (~vegetation)
    )

    mask = pavement.astype(np.uint8) * 255

    # Remove noise and fill small gaps.
    kernel = np.ones((5, 5), np.uint8)

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, kernel
    )

    mask = cv2.morphologyEx(
        mask, cv2.MORPH_CLOSE, kernel
    )

    # Identify connected pavement regions.
    count, labels, stats, centers = (
        cv2.connectedComponentsWithStats(mask)
    )

    connected = np.zeros_like(mask)

    # Select a region connected to the near-center
    # of the camera's field of view.
    candidates = []

    for label in range(1, count):
        area = stats[label, cv2.CC_STAT_AREA]

        near_center = labels[
            -15:, width // 4:3 * width // 4
        ]

        if area > 300 and np.any(near_center == label):
            candidates.append((area, label))

    if candidates:
        _, selected = max(candidates)
        connected[labels == selected] = 255

    coverage = (
        np.count_nonzero(connected) /
        connected.size
    ) * 100

    # Estimate the path center at multiple depths.
    boundaries = []

    for fraction in (0.35, 0.55, 0.75):
        row = int(connected.shape[0] * fraction)
        pixels = np.where(connected[row] > 0)[0]

        if len(pixels) < 35:
            continue

        left = int(pixels[0])
        right = int(pixels[-1])

        # Both boundaries must be visible.
        if left <= 5 or right >= width - 6:
            continue

        center = (left + right) / 2

        boundaries.append(
            (row, left, right, center)
        )

    error = None
    decision = "STOP"
    status = "UNCERTAIN PATH"

    if coverage >= 25 and len(boundaries) >= 2:
        path_center = np.mean(
            [item[3] for item in boundaries]
        )

        error = (
            (path_center - width / 2) /
            (width / 2)
        ) * 100

        status = "PATH CANDIDATE"

        if error < -8:
            decision = "LEFT"
        elif error > 8:
            decision = "RIGHT"
        else:
            decision = "STRAIGHT"

    # Create annotated visualization.
    annotated = frame.copy()
    overlay = roi.copy()

    overlay[connected > 0] = (0, 200, 0)
    overlay[vegetation] = (0, 0, 200)

    annotated[roi_start:] = cv2.addWeighted(
        roi, 0.65, overlay, 0.35, 0
    )

    cv2.line(
        annotated,
        (width // 2, roi_start),
        (width // 2, height - 1),
        (255, 255, 255), 1
    )

    for row, left, right, center in boundaries:
        y = row + roi_start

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

    cv2.rectangle(
        annotated, (0, 0), (320, 58),
        (20, 20, 20), -1
    )

    cv2.putText(
        annotated,
        f"Pavement: {coverage:.1f}%",
        (8, 17),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45, (255, 255, 255), 1
    )

    cv2.putText(
        annotated,
        f"Decision: {decision}",
        (8, 36),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45, (255, 255, 255), 1
    )

    cv2.putText(
        annotated,
        status,
        (8, 52),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.40, (255, 255, 255), 1
    )

    return {
        "coverage": float(coverage),
        "center_error": (
            None if error is None else float(error)
        ),
        "decision": decision,
        "status": status,
        "boundary_rows": len(boundaries),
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
        default="pathway_dataset/results"
    )

    args = parser.parse_args()

    source = Path(args.input)
    destination = Path(args.output)
    destination.mkdir(parents=True, exist_ok=True)

    if source.is_file():
        images = [source]
    else:
        images = sorted(
            p for p in source.iterdir()
            if p.suffix.lower() in
            (".jpg", ".jpeg", ".png")
        )

    print("=" * 60)
    print("PAWVIGATE | FOOTPATH RECOGNITION")
    print("Mode: OFFLINE IMAGE ANALYSIS")
    print("Motors: NOT USED")
    print("=" * 60)

    processed = 0

    for path in images:
        image = cv2.imread(str(path))

        if image is None:
            print(f"{path.name}: FAILED TO READ")
            continue

        result = analyze_pathway(image)

        error = result["center_error"]
        error_text = (
            "N/A" if error is None
            else f"{error:+.1f}%"
        )

        print(
            f"{path.name:12} | "
            f"Pavement: {result['coverage']:5.1f}% | "
            f"Error: {error_text:7} | "
            f"{result['decision']}"
        )

        output = destination / (
            path.stem + "_annotated.jpg"
        )

        cv2.imwrite(
            str(output), result["annotated"]
        )

        processed += 1

    print("=" * 60)
    print("Images processed:", processed)
    print("Results saved:", destination)
    print("ANALYSIS COMPLETE")


if __name__ == "__main__":
    main()
