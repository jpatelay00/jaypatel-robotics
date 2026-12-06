
import cv2
import numpy as np


def analyze_ground(image):

    frame = cv2.resize(image, (320, 240))

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    hue, sat, val = cv2.split(hsv)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    brightness = float(np.mean(gray))
    dark_pixels = float(np.mean(gray < 35) * 100)
    sharpness = float(cv2.Laplacian(
        gray, cv2.CV_64F
    ).var())

    green = (
        (hue >= 30) &
        (hue <= 95) &
        (sat >= 45) &
        (val >= 40)
    )

    brown = (
        (hue >= 5) &
        (hue <= 35) &
        (sat >= 65) &
        (val >= 40)
    )

    vegetation = green | brown

    pavement = (
        (sat <= 75) &
        (val >= 40) &
        (~vegetation)
    )

    pavement_pct = float(np.mean(pavement) * 100)
    vegetation_pct = float(np.mean(vegetation) * 100)

    status = "UNCERTAIN"

    if brightness < 45 or dark_pixels > 50:
        status = "TOO_DARK"

    elif vegetation_pct >= 25:
        status = "VEGETATION_CANDIDATE"

    elif pavement_pct >= 80:
        status = "PAVEMENT_CANDIDATE"

    annotated = frame.copy()
    overlay = frame.copy()

    overlay[pavement] = (0, 200, 0)
    overlay[vegetation] = (0, 0, 200)

    annotated = cv2.addWeighted(
        frame, 0.65, overlay, 0.35, 0
    )

    header = np.zeros((80, 320, 3), dtype=np.uint8)

    lines = [
        f"Brightness: {brightness:.1f}",
        f"Pavement: {pavement_pct:.1f}%",
        f"Vegetation: {vegetation_pct:.1f}%",
        status
    ]

    for i, line in enumerate(lines):
        cv2.putText(
            header, line,
            (6, 16 + i * 18),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.43, (255, 255, 255), 1
        )

    return {
        "brightness": brightness,
        "dark_pixels": dark_pixels,
        "sharpness": sharpness,
        "pavement": pavement_pct,
        "vegetation": vegetation_pct,
        "status": status,
        "annotated": np.vstack((header, annotated))
    }
