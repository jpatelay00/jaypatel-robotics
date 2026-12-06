import time
import cv2
import csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from demo1_pathway_follow import VisionSystem
from sensors_imu import open_imu, angle_difference
from sensors_lidar import LidarScanner
from supervised_demo import MotorGate

SPEED = 180
STOP_CM = 65
RESUME_CM = 80
CLEAR_SECONDS = 2
RESUME_DURATION = 120
MAX_DURATION = 180
MAX_DISTANCE = 1000

def save_photo(path, image):
    if not cv2.imwrite(str(path), image):
        raise RuntimeError("Photo save failed")
    print("PHOTO SAVED:", path, flush=True)

def main():
    output = Path("logs") / time.strftime(
        "demo2_gps_run_%Y%m%d_%H%M%S"
    )
    output.mkdir(parents=True)

    vision = VisionSystem()
    motors = MotorGate(True, True)
    lidar = None
    photographer = ThreadPoolExecutor(max_workers=1)
    jobs = []
    rows = []

    state = "STARTUP"
    target_heading = None
    clear_since = None
    resumed_at = None
    stopped_at = None
    stopped_sequence = None
    photo_taken = False
    ready = False
    last_print = 0
    fault_since = None
    pavement_since = None

    try:
        motors.stop()
        imu, heading_filter = open_imu()
        lidar = LidarScanner()
        vision.start()

        start = time.monotonic()
        initial_encoders = motors.encoders()

        print("PAWVIGATE | DEMO 2 - EXTENDED INTEGRATION")

        while True:
            lidar.update()
            heading = heading_filter.read()
            frames, counts, errors = vision.snapshot()

            now = time.monotonic()
            elapsed = now - start

            front = frames["front"]
            ground = frames["ground"]

            close = lidar.distance("FRONT")
            median = lidar.forward_median()
            lidar_age = lidar.last_sample_age()

            distance = motors.distance_cm(initial_encoders)

            if elapsed >= MAX_DURATION:
                print("TIME LIMIT")
                break

            if distance >= MAX_DISTANCE:
                print("ENCODER LIMIT")
                break

            if resumed_at is not None:
                if now - resumed_at >= RESUME_DURATION:
                    print("DEMO COMPLETE")
                    break

            healthy = (
                front is not None
                and ground is not None
                and now - front["received"] <= 0.65
                and now - ground["received"] <= 0.60
                and close is not None
                and median is not None
                and lidar_age is not None
                and lidar_age <= 0.35
                and heading is not None
                and heading_filter.last_good_time is not None
                and now - heading_filter.last_good_time <= 0.5
                and sum(errors.values()) == 0
            )

            if not healthy:
                motors.stop()
                clear_since = None
                pavement_since = None

                lidar_missing = (
                    close is None or median is None
                    or lidar_age is None or lidar_age > 0.35
                )

                if ready and lidar_missing:
                    if fault_since is None:
                        fault_since = now
                        print("LIDAR RECOVERY - MOTORS STOPPED")

                    if now - fault_since < 3:
                        time.sleep(0.03)
                        continue

                if ready or elapsed >= 6:
                    print("SENSOR FAULT - ABORT")
                    print("Camera errors:", errors)
                    print("LiDAR:", close, median, lidar_age)
                    print("Heading:", heading)
                    print("Front age:", None if front is None else now-front["received"])
                    print("Ground age:", None if ground is None else now-ground["received"])
                    break

                time.sleep(0.03)
                continue

            fault_since = None

            if not ready:
                ready = True
                target_heading = heading

            front_status = front["result"]["decision"]
            ground_status = ground["result"]["status"]

            pavement = (
                front_status == "HOLD_CANDIDATE"
                and ground_status == "PAVEMENT_CANDIDATE"
            )

            error = angle_difference(
                heading, target_heading
            )

            if abs(error) > 15:
                motors.stop()
                print("HEADING ERROR - ABORT")
                break

            obstacle = min(close, median) <= STOP_CM

            if obstacle and state != "WAIT_OBSTACLE":
                motors.stop()

                if resumed_at is not None:
                    print("SECOND OBSTACLE - FINAL STOP")
                    break

                state = "WAIT_OBSTACLE"
                stopped_at = time.monotonic()
                stopped_sequence = front["sequence"]
                clear_since = None
                photo_taken = False

                print(
                    f"OBSTACLE DETECTED: {close:.1f} cm"
                )
                print("MOTORS STOPPED")

            if state == "WAIT_OBSTACLE":
                motors.stop()

                if (
                    not photo_taken
                    and front["sequence"] > stopped_sequence
                    and front["received"] > stopped_at + 0.3
                ):
                    jobs.append(photographer.submit(
                        save_photo,
                        output / "obstacle_annotated.jpg",
                        front["result"]["annotated"].copy()
                    ))
                    raw = front["result"].get("raw_frame")

                    if raw is not None:
                        jobs.append(photographer.submit(
                            save_photo,
                            output / "obstacle_raw.jpg",
                            raw.copy()
                        ))

                    photo_taken = True

                if (
                    min(close, median) >= RESUME_CM
                    and pavement
                    and photo_taken
                    and all(job.done() for job in jobs)
                    and all(job.exception() is None for job in jobs)
                ):
                    if clear_since is None:
                        clear_since = now

                    if now - clear_since >= CLEAR_SECONDS:
                        state = "RESUMED"
                        resumed_at = now
                        print("CLEAR PATH - RESUMING")
                else:
                    clear_since = None

            elif not pavement:
                motors.stop()

                if state != "WAIT_PAVEMENT":
                    print(
                        f"WAITING FOR PAVEMENT | "
                        f"Front: {front_status} | "
                        f"Ground: {ground_status}",
                        flush=True
                    )

                pavement_since = None
                state = "WAIT_PAVEMENT"

            else:
                state = (
                    "RESUMED" if resumed_at is not None
                    else "FORWARD"
                )

                if pavement_since is None:
                    pavement_since = now

                if now - pavement_since < 1.0:
                    motors.stop()
                    time.sleep(0.03)
                    continue

                correction = max(
                    -8, min(8, 0.8 * error)
                )

                motors.set_dps(
                    -(SPEED - correction),
                    -(SPEED + correction)
                )

            rows.append({
                "elapsed": round(elapsed, 3),
                "state": state,
                "lidar_cm": close,
                "heading": heading,
                "heading_error": error,
                "encoder_cm": distance,
                "front_status": front_status,
                "ground_status": ground_status
            })

            if now - last_print >= 1:
                print(
                    f"{elapsed:.1f}s | {state} | "
                    f"LiDAR {close:.1f}cm | "
                    f"Encoder {distance:.1f}cm",
                    flush=True
                )
                last_print = now

            time.sleep(0.03)

    except KeyboardInterrupt:
        print("MANUAL STOP")

    finally:
        motors.stop()
        print("FINAL MOTOR STOP")

        vision.close()

        if lidar is not None:
            lidar.close()

        photographer.shutdown(wait=True)

        for job in jobs:
            try:
                job.result()
            except Exception as exc:
                print("PHOTO ERROR:", exc)

        if rows:
            with open(output / "telemetry.csv", "w",
                      newline="") as file:
                writer = csv.DictWriter(
                    file, fieldnames=rows[0].keys()
                )
                writer.writeheader()
                writer.writerows(rows)

        print("Results:", output)

if __name__ == "__main__":
    main()
