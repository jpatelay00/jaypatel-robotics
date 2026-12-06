
import cv2
from concurrent.futures import ThreadPoolExecutor
import time
import csv
import argparse
import threading
from pathlib import Path

from picamera2 import Picamera2
from pathway_vision_v2 import analyze_pathway
from ground_vision import analyze_ground
from sensors_imu import open_imu, angle_difference
from sensors_lidar import LidarScanner


FRONT_DEVICE = (
    "/dev/v4l/by-id/"
    "usb-Sonix_Technology_Co.__Ltd."
    "_USB_2.0_Camera-video-index0"
)

STOP_CM = 50.0
RESUME_CM = 80.0
CLEAR_SECONDS = 2.0

MAX_FRONT_AGE = 0.65
MAX_GROUND_AGE = 0.60
MAX_LIDAR_AGE = 0.35
MAX_IMU_AGE = 0.50

STARTUP_SECONDS = 6.0


class VisionSystem:

    def __init__(self):

        self.stop_event = threading.Event()
        self.lock = threading.Lock()

        self.latest = {
            "front": None,
            "ground": None
        }

        self.counts = {
            "front": 0,
            "ground": 0
        }

        self.errors = {
            "front": 0,
            "ground": 0
        }

        self.workers = []

    def publish(self, name, result, received):

        with self.lock:

            self.counts[name] += 1

            self.latest[name] = {
                "result": result,
                "received": received,
                "sequence": self.counts[name]
            }

    def fail(self, name):

        with self.lock:

            self.errors[name] += 1
            self.latest[name] = None

    def snapshot(self):

        with self.lock:

            return (
                self.latest.copy(),
                self.counts.copy(),
                self.errors.copy()
            )

    def front_worker(self):

        camera = None

        try:

            camera = cv2.VideoCapture(
                FRONT_DEVICE, cv2.CAP_V4L2
            )

            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            camera.set(cv2.CAP_PROP_FPS, 10)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

            if not camera.isOpened():
                raise RuntimeError("Front camera unavailable")

            while not self.stop_event.is_set():

                ok, frame = camera.read()
                received = time.monotonic()

                if not ok or frame is None:

                    self.fail("front")
                    time.sleep(0.05)
                    continue

                result = analyze_pathway(frame)
                result["raw_frame"] = frame.copy()

                self.publish(
                    "front", result, received
                )

        except Exception as exc:

            print("FRONT ERROR:", exc)
            self.fail("front")

        finally:

            if camera is not None:
                camera.release()

    def ground_worker(self):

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

            while not self.stop_event.is_set():

                frame = camera.capture_array("main")
                received = time.monotonic()

                result = analyze_ground(frame)

                self.publish(
                    "ground", result, received
                )

        except Exception as exc:

            print("GROUND ERROR:", exc)
            self.fail("ground")

        finally:

            if camera is not None:
                camera.close()

    def start(self):

        self.workers = [
            threading.Thread(
                target=self.front_worker,
                daemon=True
            ),
            threading.Thread(
                target=self.ground_worker,
                daemon=True
            )
        ]

        for worker in self.workers:
            worker.start()

    def close(self):

        self.stop_event.set()

        for worker in self.workers:
            worker.join(timeout=3)

        if any(w.is_alive() for w in self.workers):
            print("WARNING: Camera shutdown timeout")


def fmt(value, digits=1):

    if value is None:
        return "N/A"

    return f"{value:.{digits}f}"


def save_obstacle(output, number, result):
    raw = output / f"obstacle_{number:03d}.jpg"
    annotated = output / f"obstacle_{number:03d}_annotated.jpg"

    raw_ok = cv2.imwrite(str(raw), result["raw_frame"])
    annotated_ok = cv2.imwrite(
        str(annotated), result["annotated"]
    )

    if raw_ok and annotated_ok:
        print(f"[CAPTURE] {raw.name} saved", flush=True)
    else:
        print("[CAPTURE ERROR] Image save failed", flush=True)

    return raw_ok and annotated_ok


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--seconds", type=float, default=30
    )

    args = parser.parse_args()

    stamp = time.strftime("%Y%m%d_%H%M%S")

    output = Path("logs") / (
        "demo1_pathway_" + stamp
    )

    output.mkdir(parents=True, exist_ok=True)

    vision = VisionSystem()
    lidar = None

    rows = []
    totals = {}

    photographer = ThreadPoolExecutor(max_workers=1)
    photo_jobs = []
    obstacle_events = 0
    resume_events = 0
    obstacle_latched = False
    fault_latched = False
    clear_since = None

    target_heading = None
    previous_state = None
    last_print = 0

    start = time.monotonic()

    print("=" * 70)
    print("PAWVIGATE | DEMO 1 - VISION AND OBSTACLE CAPTURE")
    print("DRY RUN ONLY | MOTORS DISABLED")
    print("=" * 70)

    try:

        imu, heading_filter = open_imu()

        lidar = LidarScanner()

        vision.start()

        start = time.monotonic()

        while time.monotonic() - start < args.seconds:

            lidar.update()

            heading = heading_filter.read()

            now = time.monotonic()
            elapsed = now - start

            frames, counts, errors = vision.snapshot()

            front = frames["front"]
            ground = frames["ground"]

            front_age = (
                now - front["received"]
                if front else None
            )

            ground_age = (
                now - ground["received"]
                if ground else None
            )

            imu_age = (
                now - heading_filter.last_good_time
                if heading_filter.last_good_time is not None
                else None
            )

            lidar_age = lidar.last_sample_age()

            front_median = lidar.forward_median()
            front_close = lidar.distance("FRONT")

            front_status = (
                front["result"]["decision"]
                if front else "NO_DATA"
            )

            ground_status = (
                ground["result"]["status"]
                if ground else "NO_DATA"
            )

            faults = []

            if (
                front_age is None or
                front_age > MAX_FRONT_AGE
            ):
                faults.append("FRONT_CAMERA")

            if (
                ground_age is None or
                ground_age > MAX_GROUND_AGE
            ):
                faults.append("GROUND_CAMERA")

            if (
                lidar_age is None or
                lidar_age > MAX_LIDAR_AGE or
                front_median is None or
                front_close is None
            ):
                faults.append("LIDAR")

            if (
                heading is None or
                imu_age is None or
                imu_age > MAX_IMU_AGE
            ):
                faults.append("IMU")

            if (
                target_heading is None and
                heading is not None
            ):
                target_heading = heading

            heading_error = (
                angle_difference(
                    heading, target_heading
                )
                if heading is not None
                and target_heading is not None
                else None
            )

            state = "STOP"
            reason = "UNINITIALIZED"

            # Priority 1: sensor availability.
            if faults:

                clear_since = None

                if elapsed >= STARTUP_SECONDS:
                    fault_latched = True

                state = (
                    "STOP_FAULT"
                    if fault_latched
                    else "STARTUP"
                )

                reason = ",".join(faults)

            elif fault_latched:

                state = "STOP_FAULT"
                reason = "RESTART_REQUIRED"

            else:

                # Priority 2: obstacle detection.
                if (
                    front_close <= STOP_CM or
                    front_median <= STOP_CM
                ):

                    if not obstacle_latched:
                        obstacle_events += 1

                        print(
                            f"[STOP] Obstacle #{obstacle_events} | "
                            f"LiDAR: {front_close:.1f} cm",
                            flush=True
                        )

                        if front is not None:
                            photo_jobs.append(
                                photographer.submit(
                                    save_obstacle,
                                    output,
                                    obstacle_events,
                                    front["result"]
                                )
                            )

                    obstacle_latched = True
                    clear_since = None

                if obstacle_latched:

                    if (
                        front_close >= RESUME_CM and
                        front_median >= RESUME_CM
                    ):

                        if clear_since is None:
                            clear_since = now

                        if now - clear_since >= CLEAR_SECONDS:

                            if (
                                front_status == "HOLD_CANDIDATE"
                                and ground_status == "PAVEMENT_CANDIDATE"
                            ):
                                obstacle_latched = False
                                resume_events += 1
                                print(
                                    "[RESUME] Clear path verified",
                                    flush=True
                                )
                            clear_since = None

                    else:

                        clear_since = None

                if obstacle_latched:

                    state = "WAIT_OBSTACLE"
                    reason = "OBSTACLE_OR_CLEAR_DELAY"

                # Priority 3: ground verification.
                elif ground_status != "PAVEMENT_CANDIDATE":

                    state = "STOP_GROUND"
                    reason = ground_status

                # Priority 4: pathway recognition.
                elif front_status == "STOP":

                    state = "STOP_PATH"
                    reason = "UNCERTAIN_PATH"

                elif front_status == "LEFT_CANDIDATE":

                    state = "LEFT_CANDIDATE"
                    reason = "FRONT_VISION"

                elif front_status == "RIGHT_CANDIDATE":

                    state = "RIGHT_CANDIDATE"
                    reason = "FRONT_VISION"

                elif front_status == "HOLD_CANDIDATE":

                    state = "HOLD_CANDIDATE"
                    reason = "OPEN_PAVEMENT"

                else:

                    state = "STOP_PATH"
                    reason = "UNKNOWN_DECISION"

            would_left = 0.0
            would_right = 0.0

            if (
                state == "HOLD_CANDIDATE"
                and heading_error is not None
                and abs(heading_error) <= 15.0
            ):
                correction = max(
                    -8.0, min(8.0, 0.8 * heading_error)
                )
                would_left = -(60.0 - correction)
                would_right = -(60.0 + correction)

            totals[state] = totals.get(state, 0) + 1

            rows.append({
                "elapsed": round(elapsed, 3),
                "state": state,
                "reason": reason,
                "front_status": front_status,
                "ground_status": ground_status,
                "front_median_cm": front_median,
                "front_close_cm": front_close,
                "heading": heading,
                "heading_error": heading_error,
                "front_receive_age": front_age,
                "ground_receive_age": ground_age,
                "lidar_receive_age": lidar_age,
                "imu_age": imu_age,
                "front_frames": counts["front"],
                "ground_frames": counts["ground"],
                "front_errors": errors["front"],
                "ground_errors": errors["ground"],
                "imu_rejected": heading_filter.rejected,
                "valid_lidar_packets": lidar.valid_packets,
                "invalid_lidar_packets": lidar.invalid_packets,
                "motor_command": "DISABLED",
                "would_left_dps": would_left,
                "would_right_dps": would_right,
                "obstacle_events": obstacle_events,
                "resume_events": resume_events
            })

            changed = state != previous_state

            if changed or now - last_print >= 1.0:

                print(
                    f"{elapsed:5.1f}s | "
                    f"{state:16} | "
                    f"LiDAR: {fmt(front_close)}cm | "
                    f"IMU: {fmt(heading)}deg | "
                    f"{reason}",
                    flush=True
                )

                last_print = now
                previous_state = state

            time.sleep(0.03)

    except KeyboardInterrupt:

        print("\nTest interrupted")

    except Exception as exc:

        print("CONTROLLER ERROR:", exc)

    finally:

        vision.close()
        photographer.shutdown(wait=True)

        saved = 0
        for job in photo_jobs:
            try:
                saved += int(job.result())
            except Exception as exc:
                print("PHOTO ERROR:", exc)

        print("Obstacle events:", obstacle_events)
        print("Resume events:", resume_events)
        print("Saved obstacle image pairs:", saved)

        if lidar is not None:

            print(
                "LiDAR valid packets:",
                lidar.valid_packets
            )

            print(
                "LiDAR invalid packets:",
                lidar.invalid_packets
            )

            lidar.close()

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

        frames, counts, errors = vision.snapshot()

        for name in ("front", "ground"):

            if frames[name]:

                cv2.imwrite(
                    str(output / (name + "_latest.jpg")),
                    frames[name]["result"]["annotated"]
                )

        print("=" * 70)
        print("CONTROLLER SUMMARY")

        for state, count in totals.items():
            print(f"{state}: {count} samples")

        print("Front frames:", counts["front"])
        print("Ground frames:", counts["ground"])
        print("Front errors:", errors["front"])
        print("Ground errors:", errors["ground"])
        print("Logged samples:", len(rows))
        print("Results:", output)
        print("MOTORS NOT USED")
        print("=" * 70)


if __name__ == "__main__":
    main()
