
import time
import math
import statistics
import serial
import easygopigo3

# ==========================================
# PAWVIGATE - DEMO 4
# TRIAL 3: STOP, WAIT, RESUME, WALL STOP
# ==========================================

PORT = "/dev/ttyUSB0"
BAUD = 230400

FORWARD_ANGLE = 270
ANGLE_TOLERANCE = 10

STOP_DISTANCE_CM = 50
RESUME_DISTANCE_CM = 80

MOTOR_SPEED = 120

CLEAR_TIME_SECONDS = 2.0
MAX_DATA_AGE = 0.25
MIN_FRESH_POINTS = 3
MIN_CONFIDENCE = 20

MAX_TRAVEL_CM = 190
MAX_TEST_TIME = 60.0
WHEEL_DIAMETER_CM = 6.6

HEADER = b"\x54\x2c"
PACKET_SIZE = 47


def crc8(data):
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x4D) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def angle_difference(a, b):
    return abs((a - b + 180) % 360 - 180)


def main():
    robot = None
    lidar = None

    buffer = bytearray()
    measurements = []

    valid_packets = 0
    invalid_packets = 0

    stop_events = 0
    resume_events = 0

    state = "PREFLIGHT"
    stop_reason = "NOT STARTED"

    clear_since = None
    last_forward_point = None
    last_print = 0

    initial_encoders = None
    start_time = None
    travel_cm = 0.0

    print("================================")
    print("PAWVIGATE - DEMO 4")
    print("STOP, WAIT, RESUME, WALL STOP")
    print("================================")
    print("Trial: 3")
    print("Motor speed:", MOTOR_SPEED, "DPS")
    print("Stop threshold:", STOP_DISTANCE_CM, "cm")
    print("Resume threshold:", RESUME_DISTANCE_CM, "cm")
    print("Maximum travel:", MAX_TRAVEL_CM, "cm")
    print("Maximum test time:", MAX_TEST_TIME, "s")
    print("--------------------------------")

    try:
        robot = easygopigo3.EasyGoPiGo3()
        robot.stop()
        robot.set_speed(MOTOR_SPEED)
        robot.reset_encoders()

        initial_encoders = robot.read_encoders()

        lidar = serial.Serial(
            PORT, BAUD, timeout=0.02
        )

        time.sleep(0.5)
        lidar.reset_input_buffer()

        start_time = time.monotonic()

        print("Robot initialized")
        print("LiDAR connected")
        print("Motors stopped")
        print("Checking forward path...")

        while True:
            now = time.monotonic()

            # Absolute experiment timeout
            if now - start_time >= MAX_TEST_TIME:
                stop_reason = "MAXIMUM TEST TIME"
                break

            # Encoder-based backup travel limit
            left, right = robot.read_encoders()
            left_start, right_start = initial_encoders

            circumference = math.pi * WHEEL_DIAMETER_CM

            left_cm = (
                abs(left - left_start)
                / 360.0 * circumference
            )

            right_cm = (
                abs(right - right_start)
                / 360.0 * circumference
            )

            travel_cm = (left_cm + right_cm) / 2

            if travel_cm >= MAX_TRAVEL_CM:
                stop_reason = "TRAVEL LIMIT REACHED"
                break

            # Read LiDAR packets
            buffer.extend(lidar.read(256))

            while len(buffer) >= PACKET_SIZE:
                pos = buffer.find(HEADER)

                if pos < 0:
                    buffer = buffer[-1:]
                    break

                del buffer[:pos]

                if len(buffer) < PACKET_SIZE:
                    break

                packet = bytes(buffer[:PACKET_SIZE])

                if crc8(packet[:46]) != packet[46]:
                    invalid_packets += 1
                    del buffer[0]
                    continue

                del buffer[:PACKET_SIZE]
                valid_packets += 1

                start_angle = int.from_bytes(
                    packet[4:6], "little"
                ) / 100.0

                end_angle = int.from_bytes(
                    packet[42:44], "little"
                ) / 100.0

                span = (end_angle - start_angle) % 360
                packet_time = time.monotonic()

                for i in range(12):
                    offset = 6 + i * 3

                    angle = (
                        start_angle + span * i / 11
                    ) % 360

                    distance_cm = int.from_bytes(
                        packet[offset:offset + 2],
                        "little"
                    ) / 10.0

                    confidence = packet[offset + 2]

                    if (
                        angle_difference(
                            angle, FORWARD_ANGLE
                        ) <= ANGLE_TOLERANCE
                        and 5 <= distance_cm <= 1200
                        and confidence >= MIN_CONFIDENCE
                    ):
                        measurements.append(
                            (packet_time, distance_cm)
                        )
                        last_forward_point = packet_time

            now = time.monotonic()

            measurements = [
                (t, d)
                for t, d in measurements
                if now - t <= MAX_DATA_AGE
            ]

            fresh = (
                last_forward_point is not None
                and now - last_forward_point <= MAX_DATA_AGE
                and len(measurements) >= MIN_FRESH_POINTS
            )

            if not fresh:
                clear_since = None

                if state in ("MOVING", "RESUMED"):
                    stop_reason = "SENSOR DATA LOST"
                    print("EMERGENCY STOP: SENSOR DATA LOST")
                    break

                if (
                    state == "PREFLIGHT"
                    and now - start_time > 3.0
                ):
                    stop_reason = "PREFLIGHT SENSOR TIMEOUT"
                    break

                continue

            distances = [d for _, d in measurements]
            distance = statistics.median(distances)

            close_points = sum(
                d <= STOP_DISTANCE_CM
                for d in distances
            )

            obstacle_detected = (
                close_points >= 3
                or distance <= STOP_DISTANCE_CM
            )

            path_clear = (
                distance >= RESUME_DISTANCE_CM
                and close_points == 0
            )

            if now - last_print >= 0.3:
                print(
                    f"State: {state} | "
                    f"Distance: {distance:.1f} cm | "
                    f"Travel: {travel_cm:.1f} cm | "
                    f"Points: {len(distances)}"
                )
                last_print = now

            # ------------------------------
            # PHASE 1: INITIAL APPROACH
            # ------------------------------
            if state == "PREFLIGHT":

                if obstacle_detected:
                    robot.stop()
                    state = "WAITING"
                    stop_events += 1
                    clear_since = None

                    print("FIRST OBSTACLE DETECTED")
                    print("WAITING FOR CLEAR PATH")

                else:
                    robot.backward()
                    state = "MOVING"

                    print("--------------------------------")
                    print("STARTING FORWARD MOVEMENT")
                    print("--------------------------------")

            # ------------------------------
            # PHASE 2: STOP AT BOX
            # ------------------------------
            elif state == "MOVING":

                if obstacle_detected:
                    robot.stop()
                    state = "WAITING"
                    stop_events += 1
                    clear_since = None

                    print("--------------------------------")
                    print("FIRST OBSTACLE DETECTED")
                    print(
                        "Stop distance:",
                        round(distance, 1),
                        "cm"
                    )
                    print("MOTORS STOPPED")
                    print("WAITING FOR CLEAR PATH")
                    print("--------------------------------")

            # ------------------------------
            # PHASE 3: WAIT FOR REMOVAL
            # ------------------------------
            elif state == "WAITING":

                if obstacle_detected:
                    clear_since = None

                elif path_clear:

                    if clear_since is None:
                        clear_since = now

                        print("--------------------------------")
                        print("CLEAR PATH DETECTED")
                        print("VERIFYING FOR 2 SECONDS")
                        print("--------------------------------")

                    elif now - clear_since >= CLEAR_TIME_SECONDS:

                        # Recheck travel limit
                        left, right = robot.read_encoders()

                        left_cm = (
                            abs(left - left_start)
                            / 360.0 * circumference
                        )

                        right_cm = (
                            abs(right - right_start)
                            / 360.0 * circumference
                        )

                        travel_cm = (
                            left_cm + right_cm
                        ) / 2

                        if travel_cm >= MAX_TRAVEL_CM:
                            stop_reason = "TRAVEL LIMIT REACHED"
                            break

                        robot.backward()
                        state = "RESUMED"
                        resume_events += 1
                        clear_since = None

                        print("--------------------------------")
                        print("PATH CLEAR FOR 2 SECONDS")
                        print("RESUMING MOVEMENT")
                        print("NEXT TARGET: WALL")
                        print("--------------------------------")

                else:
                    clear_since = None

            # ------------------------------
            # PHASE 4: STOP AT WALL
            # ------------------------------
            elif state == "RESUMED":

                if obstacle_detected:
                    robot.stop()
                    stop_events += 1

                    print("--------------------------------")
                    print("SECOND OBSTACLE DETECTED")
                    print(
                        "Stop distance:",
                        round(distance, 1),
                        "cm"
                    )
                    print("MOTORS STOPPED")
                    print("FINAL WALL STOP COMPLETE")
                    print("--------------------------------")

                    stop_reason = "SECOND OBSTACLE DETECTED"
                    break

    except KeyboardInterrupt:
        stop_reason = "MANUAL INTERRUPT"

    except Exception as error:
        stop_reason = "ERROR: " + repr(error)

    finally:
        if robot is not None:
            robot.stop()
            print("MOTORS STOPPED")

        if lidar is not None:
            lidar.close()
            print("LiDAR disconnected")

        print("--------------------------------")
        print("DEMO 4 FINAL RESULTS")
        print("--------------------------------")
        print("Valid packets:", valid_packets)
        print("Invalid packets:", invalid_packets)
        print("Obstacle stop events:", stop_events)
        print("Resume events:", resume_events)
        print(
            "Estimated encoder travel:",
            round(travel_cm, 1),
            "cm"
        )
        print("Stop reason:", stop_reason)
        print("DEMO 4 TEST COMPLETE")


if __name__ == "__main__":
    main()
