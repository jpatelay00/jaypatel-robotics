
import time
import math
import statistics
import serial
import easygopigo3
import board
import busio
import adafruit_bno055

# ==========================================
# PAWVIGATE - DEMO 5
# IMU HEADING + LIDAR OBSTACLE STOP
# ==========================================

PORT = "/dev/ttyUSB0"
BAUD = 230400

FORWARD_ANGLE = 270
ANGLE_TOLERANCE = 10

STOP_DISTANCE_CM = 55

BASE_SPEED = 80
MIN_SPEED = 45
MAX_SPEED = 110

# Proportional heading correction
KP = 1.5
MAX_CORRECTION = 25

# Limits
MAX_TRAVEL_CM = 100
MAX_TEST_TIME = 30.0

# LiDAR filtering
MAX_DATA_AGE = 0.25
MIN_FRESH_POINTS = 3
MIN_CONFIDENCE = 20

# IMU update rate
IMU_INTERVAL = 0.15
IMU_TIMEOUT = 1.0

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


def angle_difference(start, end):
    return (end - start + 180) % 360 - 180


def angular_distance(a, b):
    return abs(angle_difference(a, b))


def get_heading(imu):
    euler = imu.euler

    if euler is None or euler[0] is None:
        return None

    return float(euler[0])


def main():
    robot = None
    lidar = None

    buffer = bytearray()
    measurements = []

    valid_packets = 0
    invalid_packets = 0

    corrections = 0
    max_heading_error = 0.0

    initial_heading = None
    final_heading = None
    last_heading = None

    last_imu_update = 0
    last_valid_imu = None
    last_forward_point = None
    last_print = 0

    stop_reason = "NOT STARTED"
    travel_cm = 0.0

    print("================================")
    print("PAWVIGATE - DEMO 5")
    print("IMU HEADING + LIDAR STOP")
    print("================================")
    print("Base motor speed:", BASE_SPEED, "DPS")
    print("Stop threshold:", STOP_DISTANCE_CM, "cm")
    print("Heading correction gain:", KP)
    print("Maximum travel:", MAX_TRAVEL_CM, "cm")
    print("Maximum time:", MAX_TEST_TIME, "s")
    print("--------------------------------")

    try:
        robot = easygopigo3.EasyGoPiGo3()
        robot.stop()

        # Initialize IMU using Demo 2 method
        i2c = busio.I2C(board.SCL, board.SDA)
        imu = adafruit_bno055.BNO055_I2C(i2c)

        print("IMU connected")
        print("IMU calibration:", imu.calibration_status)

        lidar = serial.Serial(
            PORT,
            BAUD,
            timeout=0.02
        )

        time.sleep(0.5)
        lidar.reset_input_buffer()

        print("LiDAR connected")

        # Read initial heading while stationary
        headings = []

        for _ in range(5):
            heading = get_heading(imu)

            if heading is not None:
                headings.append(heading)

            time.sleep(0.15)

        if not headings:
            raise RuntimeError(
                "No valid initial IMU heading"
            )

        x = sum(
            math.cos(math.radians(h))
            for h in headings
        )

        y = sum(
            math.sin(math.radians(h))
            for h in headings
        )

        initial_heading = (
            math.degrees(math.atan2(y, x)) % 360
        )

        last_heading = initial_heading
        last_valid_imu = time.monotonic()

        print(
            "Initial heading:",
            round(initial_heading, 3)
        )

        print("Starting in 3 seconds...")
        time.sleep(3)

        robot.reset_encoders()
        initial_encoders = robot.read_encoders()

        start_time = time.monotonic()

        # Start with motors stopped until LiDAR
        # confirms a valid forward measurement.
        moving = False

        while True:
            now = time.monotonic()

            if now - start_time >= MAX_TEST_TIME:
                stop_reason = "MAXIMUM TEST TIME"
                break

            left, right = robot.read_encoders()
            left_start, right_start = initial_encoders

            circumference = (
                math.pi * WHEEL_DIAMETER_CM
            )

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

            # ------------------------------
            # READ LIDAR
            # ------------------------------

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

                span = (
                    end_angle - start_angle
                ) % 360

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
                        angular_distance(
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
                and now - last_forward_point
                <= MAX_DATA_AGE
                and len(measurements)
                >= MIN_FRESH_POINTS
            )

            if not fresh:
                if moving:
                    stop_reason = "LIDAR DATA LOST"
                    print("EMERGENCY STOP: LIDAR DATA LOST")
                    break

                if now - start_time > 3:
                    stop_reason = "PREFLIGHT LIDAR TIMEOUT"
                    break

                continue

            distances = [
                d for _, d in measurements
            ]

            distance = statistics.median(
                distances
            )

            close_points = sum(
                d <= STOP_DISTANCE_CM
                for d in distances
            )

            obstacle_detected = (
                close_points >= 3
                or distance <= STOP_DISTANCE_CM
            )

            # Obstacle detection takes priority
            if obstacle_detected:
                stop_reason = "OBSTACLE DETECTED"

                print("--------------------------------")
                print("LIDAR OBSTACLE DETECTED")
                print(
                    "Stop distance:",
                    round(distance, 1),
                    "cm"
                )
                print("MOTORS STOPPING")
                print("--------------------------------")
                break

            # ------------------------------
            # READ IMU + CORRECT HEADING
            # ------------------------------

            if now - last_imu_update >= IMU_INTERVAL:
                heading = get_heading(imu)
                last_imu_update = now

                if heading is not None:
                    last_heading = heading
                    last_valid_imu = now

                    error = angle_difference(
                        heading,
                        initial_heading
                    )

                    max_heading_error = max(
                        max_heading_error,
                        abs(error)
                    )

                    # Differential steering correction
                    correction = max(
                        -MAX_CORRECTION,
                        min(
                            MAX_CORRECTION,
                            KP * error
                        )
                    )

                    # Physical forward is negative
                    # GoPiGo3 motor direction.
                    #
                    # Positive correction increases
                    # right-wheel forward speed.
                    left_speed = -(
                        BASE_SPEED - correction
                    )

                    right_speed = -(
                        BASE_SPEED + correction
                    )

                    left_speed = max(
                        -MAX_SPEED,
                        min(-MIN_SPEED, left_speed)
                    )

                    right_speed = max(
                        -MAX_SPEED,
                        min(-MIN_SPEED, right_speed)
                    )

                    robot.set_motor_dps(
                        robot.MOTOR_LEFT,
                        left_speed
                    )

                    robot.set_motor_dps(
                        robot.MOTOR_RIGHT,
                        right_speed
                    )

                    moving = True

                    if abs(error) > 1.0:
                        corrections += 1

                elif now - last_valid_imu > IMU_TIMEOUT:
                    stop_reason = "IMU DATA LOST"
                    print("EMERGENCY STOP: IMU DATA LOST")
                    break

            if now - last_print >= 0.5:
                heading_text = (
                    f"{last_heading:.2f}"
                    if last_heading is not None
                    else "N/A"
                )

                print(
                    f"Distance: {distance:.1f} cm | "
                    f"Heading: {heading_text} | "
                    f"Travel: {travel_cm:.1f} cm"
                )

                last_print = now

    except KeyboardInterrupt:
        stop_reason = "MANUAL INTERRUPT"

    except Exception as error:
        stop_reason = "ERROR: " + repr(error)

    finally:
        if robot is not None:
            robot.stop()
            print("MOTORS STOPPED")

        # Read final heading after motors stop
        if initial_heading is not None:
            try:
                time.sleep(0.5)

                final_heading = get_heading(imu)

                if final_heading is not None:
                    final_error = angle_difference(
                        final_heading,
                        initial_heading
                    )

                    print(
                        "Final heading:",
                        round(final_heading, 3)
                    )

                    print(
                        "Final heading error:",
                        round(final_error, 3)
                    )
            except Exception as error:
                print("Final IMU read error:", error)

        if lidar is not None:
            lidar.close()
            print("LiDAR disconnected")

        print("--------------------------------")
        print("DEMO 5 FINAL RESULTS")
        print("--------------------------------")

        print("Initial heading:", initial_heading)
        print("Final heading:", final_heading)
        print(
            "Maximum observed heading error:",
            round(max_heading_error, 3)
        )
        print("Heading correction updates:", corrections)
        print(
            "Estimated encoder travel:",
            round(travel_cm, 1),
            "cm"
        )
        print("Valid LiDAR packets:", valid_packets)
        print("Invalid LiDAR packets:", invalid_packets)
        print("Stop reason:", stop_reason)
        print("DEMO 5 TEST COMPLETE")


if __name__ == "__main__":
    main()
