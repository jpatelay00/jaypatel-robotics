
import cv2
import time
import csv
import argparse
import threading
from pathlib import Path
from picamera2 import Picamera2

from pathway_vision_v2 import analyze_pathway
from ground_vision import analyze_ground


FRONT_DEVICE = (
    "/dev/v4l/by-id/"
    "usb-Sonix_Technology_Co.__Ltd."
    "_USB_2.0_Camera-video-index0"
)


def main():

    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=20)
    args = parser.parse_args()

    output = Path("pathway_dataset/live_tests")
    output.mkdir(parents=True, exist_ok=True)

    stamp = time.strftime("%Y%m%d_%H%M%S")
    output = output / stamp
    output.mkdir(exist_ok=True)

    stop = threading.Event()
    lock = threading.Lock()

    latest = {
        "front": None,
        "ground": None
    }

    counts = {
        "front": 0,
        "ground": 0
    }

    errors = {
        "front": 0,
        "ground": 0
    }

    def publish(name, result, received, sensor_ns=None):

        with lock:
            counts[name] += 1

            latest[name] = {
                "result": result,
                "received": received,
                "sensor_ns": sensor_ns,
                "sequence": counts[name]
            }

    def front_worker():

        camera = None

        try:
            camera = cv2.VideoCapture(
                FRONT_DEVICE, cv2.CAP_V4L2
            )

            camera.set(
                cv2.CAP_PROP_FRAME_WIDTH, 640
            )

            camera.set(
                cv2.CAP_PROP_FRAME_HEIGHT, 480
            )

            camera.set(cv2.CAP_PROP_FPS, 10)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not camera.isOpened():
                raise RuntimeError("Front camera unavailable")

            while not stop.is_set():

                ok, frame = camera.read()
                received = time.monotonic()

                if not ok or frame is None:

                    with lock:
                        errors["front"] += 1
                        latest["front"] = None

                    time.sleep(0.05)
                    continue

                result = analyze_pathway(frame)

                publish("front", result, received)

        except Exception as exc:

            print("FRONT ERROR:", exc)

            with lock:
                errors["front"] += 1
                latest["front"] = None

        finally:
            if camera is not None:
                camera.release()

    def ground_worker():

        camera = None

        try:
            cameras = Picamera2.global_camera_info()

            index = next(
                c["Num"] for c in cameras
                if c["Model"] == "imx219"
            )

            camera = Picamera2(index)

            config = camera.create_video_configuration(
                main={
                    "size": (320, 240),
                    "format": "RGB888"
                },
                controls={"FrameRate": 5},
                buffer_count=4,
                queue=False
            )

            camera.configure(config)
            camera.start()

            while not stop.is_set():

                request = camera.capture_request()

                try:
                    received = time.monotonic()

                    frame = request.make_array(
                        "main"
                    ).copy()

                    metadata = request.get_metadata()

                    sensor_ns = metadata.get(
                        "SensorTimestamp"
                    )

                finally:
                    request.release()

                result = analyze_ground(frame)

                publish(
                    "ground", result,
                    received, sensor_ns
                )

        except Exception as exc:

            print("GROUND ERROR:", exc)

            with lock:
                errors["ground"] += 1
                latest["ground"] = None

        finally:
            if camera is not None:
                camera.close()

    workers = [
        threading.Thread(
            target=front_worker, daemon=True
        ),
        threading.Thread(
            target=ground_worker, daemon=True
        )
    ]

    print("=" * 65)
    print("PAWVIGATE | LIVE DUAL CAMERA TEST")
    print("MOTORS NOT USED")
    print("=" * 65)

    for worker in workers:
        worker.start()

    start = time.monotonic()
    rows = []

    try:

        while time.monotonic() - start < args.seconds:

            time.sleep(1)

            with lock:
                front = latest["front"]
                ground = latest["ground"]
                current_counts = counts.copy()

            now = time.monotonic()

            front_age = (
                now - front["received"]
                if front else None
            )

            ground_age = (
                now - ground["received"]
                if ground else None
            )

            front_status = (
                front["result"]["decision"]
                if front else "NO DATA"
            )

            ground_status = (
                ground["result"]["status"]
                if ground else "NO DATA"
            )

            front_age_text = (
                f"{front_age:.2f}s"
                if front_age is not None else "N/A"
            )

            ground_age_text = (
                f"{ground_age:.2f}s"
                if ground_age is not None else "N/A"
            )

            elapsed = now - start

            print(
                f"{elapsed:5.1f}s | "
                f"Front: {front_status} "
                f"({front_age_text}) | "
                f"Ground: {ground_status} "
                f"({ground_age_text})",
                flush=True
            )

            rows.append({
                "elapsed": round(elapsed, 3),
                "front_status": front_status,
                "ground_status": ground_status,
                "front_receive_age": front_age,
                "ground_receive_age": ground_age,
                "front_frames": current_counts["front"],
                "ground_frames": current_counts["ground"],
                "ground_sensor_timestamp_ns": (
                    ground["sensor_ns"] if ground else None
                ),
                "motor_command": "DISABLED"
            })

            if front:
                cv2.imwrite(
                    str(output / "front_latest.jpg"),
                    front["result"]["annotated"]
                )

            if ground:
                cv2.imwrite(
                    str(output / "ground_latest.jpg"),
                    ground["result"]["annotated"]
                )

    except KeyboardInterrupt:
        print("\nTest interrupted")

    finally:

        stop.set()

        for worker in workers:
            worker.join(timeout=3)

        elapsed = time.monotonic() - start

        if rows:
            with open(
                output / "telemetry.csv",
                "w", newline=""
            ) as file:

                writer = csv.DictWriter(
                    file, fieldnames=rows[0].keys()
                )

                writer.writeheader()
                writer.writerows(rows)

        print("=" * 65)
        print("LIVE VISION SUMMARY")
        print(f"Duration: {elapsed:.2f}s")

        for name in ("front", "ground"):
            print(f"{name} frames: {counts[name]}")
            print(
                f"{name} average FPS: "
                f"{counts[name] / max(elapsed, 0.01):.2f}"
            )
            print(f"{name} errors: {errors[name]}")

        if any(w.is_alive() for w in workers):
            print("WARNING: Camera worker did not exit promptly")

        print("Results:", output)
        print("MOTORS NOT USED")
        print("=" * 65)


if __name__ == "__main__":
    main()
