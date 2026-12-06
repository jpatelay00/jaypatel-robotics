
import time
import serial
import statistics
import easygopigo3

# PAWVIGATE - DEMO 3
# Moving Trial 3: Precision Obstacle Stopping

PORT = "/dev/ttyUSB0"
BAUD = 230400

FORWARD_ANGLE = 270
ANGLE_TOLERANCE = 10

# Distances measured from the LiDAR
STOP_DISTANCE_CM = 30
START_DISTANCE_CM = 75
SENSOR_TO_FRONT_CM = 6

# Movement settings
MOTOR_SPEED = 120
MAX_DRIVE_TIME = 10.0

# Sensor safety settings
MAX_DATA_AGE = 0.25
MIN_FRESH_POINTS = 3
MAX_SENSOR_RANGE_CM = 1200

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


def main():
    robot = None
    lidar = None

    moving = False
    buffer = bytearray()
    measurements = []

    valid_packets = 0
    invalid_packets = 0

    stop_reason = "NOT STARTED"
    final_distance = None
    stop_command_distance = None

    drive_start = None
    last_forward_point = None

    print("================================")
    print("PAWVIGATE - DEMO 3 AUTO STOP")
    print("================================")
    print("Trial: 3 - Precision Stopping")
    print("Forward: Bottom-camera side")
    print("LiDAR forward angle:", FORWARD_ANGLE)
    print("Forward sector: 260-280 degrees")
    print("Stop threshold:", STOP_DISTANCE_CM, "cm")
    print("Sensor-to-front offset:", SENSOR_TO_FRONT_CM, "cm")
    print("Motor speed:", MOTOR_SPEED, "DPS")
    print("Maximum drive time:", MAX_DRIVE_TIME, "s")
    print("--------------------------------")

    try:
        robot = easygopigo3.EasyGoPiGo3()
        robot.stop()
        robot.set_speed(MOTOR_SPEED)

        lidar = serial.Serial(
            PORT,
            BAUD,
            timeout=0.02
        )

        time.sleep(0.5)
        lidar.reset_input_buffer()

        print("Robot initialized")
        print("LiDAR connected")
        print("Motors stopped")
        print("Checking obstacle distance...")

        start = time.monotonic()
        last_print = 0

        while True:
            now = time.monotonic()

            # Preflight timeout
            if not moving and now - start > 3.0:
                stop_reason = "PREFLIGHT TIMEOUT"
                break

            # Driving safety checks
            if moving:
                if now - drive_start >= MAX_DRIVE_TIME:
                    stop_reason = "MAXIMUM DRIVE TIME"
                    break

                if (
                    last_forward_point is None
                    or now - last_forward_point > MAX_DATA_AGE
                ):
                    stop_reason = "STALE LIDAR DATA"
                    break

            # Read incoming LiDAR data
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
                ) / 100

                end_angle = int.from_bytes(
                    packet[42:44], "little"
                ) / 100

                span = (end_angle - start_angle) % 360
                packet_time = time.monotonic()

                for i in range(12):
                    offset = 6 + i * 3

                    angle = (
                        start_angle + span * i / 11
                    ) % 360

                    distance_cm = int.from_bytes(
                        packet[offset:offset+2],
                        "little"
                    ) / 10

                    confidence = packet[offset+2]

                    difference = (
                        (angle - FORWARD_ANGLE + 180)
                        % 360
                    ) - 180

                    if (
                        abs(difference) <= ANGLE_TOLERANCE
                        and 5 <= distance_cm <= MAX_SENSOR_RANGE_CM
                        and confidence >= 20
                    ):
                        measurements.append(
                            (packet_time, distance_cm)
                        )
                        last_forward_point = packet_time

            now = time.monotonic()

            # Discard old measurements
            measurements = [
                (t, d)
                for t, d in measurements
                if now - t <= MAX_DATA_AGE
            ]

            if len(measurements) < MIN_FRESH_POINTS:
                if moving:
                    stop_reason = "INSUFFICIENT FRESH DATA"
                    break
                continue

            distances = [d for _, d in measurements]
            distance = statistics.median(distances)
            final_distance = distance

            if now - last_print >= 0.2:
                print(
                    f"Distance: {distance:.1f} cm "
                    f"| Estimated bumper clearance: "
                    f"{distance - SENSOR_TO_FRONT_CM:.1f} cm "
                    f"| Points: {len(distances)}"
                )
                last_print = now

            # Stop if multiple points detect an obstacle
            close_points = sum(
                d <= STOP_DISTANCE_CM
                for d in distances
            )

            if (
                close_points >= 3
                or distance <= STOP_DISTANCE_CM
            ):
                stop_command_distance = distance
                stop_reason = "OBSTACLE DETECTED"
                break

            # Start movement after preflight
            if not moving:
                if distance < START_DISTANCE_CM:
                    stop_reason = "OBSTACLE TOO CLOSE TO START"
                    break

                print("--------------------------------")
                print(
                    "Preflight distance:",
                    round(distance, 1),
                    "cm"
                )
                print("Starting forward movement")
                print("--------------------------------")

                # Physical forward is bottom-camera side
                robot.backward()

                drive_start = time.monotonic()
                moving = True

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
        print("Valid packets:", valid_packets)
        print("Invalid packets:", invalid_packets)

        if final_distance is not None:
            print(
                "Last measured distance:",
                round(final_distance, 1),
                "cm"
            )

        if stop_command_distance is not None:
            print(
                "Distance at stop decision:",
                round(stop_command_distance, 1),
                "cm"
            )
            print(
                "Estimated clearance at decision:",
                round(
                    stop_command_distance -
                    SENSOR_TO_FRONT_CM, 1
                ),
                "cm"
            )

        if drive_start is not None:
            print(
                "Driving duration:",
                round(
                    time.monotonic() - drive_start, 2
                ),
                "seconds (includes shutdown)"
            )

        print("Stop reason:", stop_reason)
        print("DEMO 3 TEST COMPLETE")


if __name__ == "__main__":
    main()
