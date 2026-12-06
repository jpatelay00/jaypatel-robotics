# File: /home/pawvigate/Pawvigate_Tests/demo5_right_turn.py
#
# PAWVIGATE - DEMO 5
# STAGE 2 - TRIAL 5
# CORRECTED RIGHT-TURN MOTOR POLARITY
#
# IMPORTANT:
# Run only in a spacious, level test area.
# The 20 cm LiDAR threshold is experimental,
# not a verified collision-free turning radius.

import time
import math
import serial
import board
import busio
import adafruit_bno055
import easygopigo3

PORT = "/dev/ttyUSB0"
BAUD = 230400

PACKET_SIZE = 47
HEADER = b"\x54\x2c"
MIN_CONFIDENCE = 20

TURN_SPEED_DPS = 45
TARGET_TURN_DEG = 90.0
HEADING_TOLERANCE = 5.0

MIN_TURN_CLEARANCE_CM = 20.0
MAX_TURN_TIME = 12.0
MAX_SCAN_AGE = 0.35
MAX_IMU_FAILURES = 3

# Set False for a stationary sensor-only dry run.
# Set True only after checking the turning area.
ENABLE_MOTORS = True

SECTORS = {
    "FRONT": 270,
    "FRONT_RIGHT": 315,
    "RIGHT": 0,
    "REAR_RIGHT": 45,
    "REAR": 90,
    "REAR_LEFT": 135,
    "LEFT": 180,
    "FRONT_LEFT": 225
}

SECTOR_WIDTH = 20

robot = None
lidar = None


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


def get_heading(imu):
    try:
        euler = imu.euler

        if euler is None or euler[0] is None:
            return None

        heading = float(euler[0])

        if not math.isfinite(heading):
            return None

        return heading % 360

    except (OSError, RuntimeError, ValueError):
        return None


class LidarScanner:

    def __init__(self, connection):
        self.connection = connection
        self.buffer = bytearray()

        self.samples = {
            name: []
            for name in SECTORS
        }

        self.valid_packets = 0
        self.invalid_packets = 0

    def update(self):
        self.buffer.extend(
            self.connection.read(512)
        )

        while len(self.buffer) >= PACKET_SIZE:
            pos = self.buffer.find(HEADER)

            if pos < 0:
                self.buffer = self.buffer[-1:]
                break

            del self.buffer[:pos]

            if len(self.buffer) < PACKET_SIZE:
                break

            packet = bytes(
                self.buffer[:PACKET_SIZE]
            )

            if crc8(packet[:46]) != packet[46]:
                self.invalid_packets += 1
                del self.buffer[0]
                continue

            del self.buffer[:PACKET_SIZE]
            self.valid_packets += 1

            start_angle = int.from_bytes(
                packet[4:6],
                "little"
            ) / 100.0

            end_angle = int.from_bytes(
                packet[42:44],
                "little"
            ) / 100.0

            span = (
                end_angle - start_angle
            ) % 360

            now = time.monotonic()

            for i in range(12):
                offset = 6 + i * 3

                angle = (
                    start_angle
                    + span * i / 11
                ) % 360

                distance = int.from_bytes(
                    packet[offset:offset + 2],
                    "little"
                ) / 10.0

                confidence = packet[offset + 2]

                if not (
                    5 <= distance <= 1200
                    and confidence >= MIN_CONFIDENCE
                ):
                    continue

                for name, center in SECTORS.items():
                    separation = abs(
                        (angle - center + 180)
                        % 360 - 180
                    )

                    if separation <= SECTOR_WIDTH:
                        self.samples[name].append(
                            (now, distance)
                        )

        cutoff = time.monotonic() - MAX_SCAN_AGE

        for name in SECTORS:
            self.samples[name] = [
                item
                for item in self.samples[name]
                if item[0] >= cutoff
            ]

    def nearest(self, name):
        values = [
            distance
            for timestamp, distance
            in self.samples[name]
        ]

        if not values:
            return None

        return min(values)

    def all_sectors_fresh(self):
        return all(
            len(self.samples[name]) >= 3
            for name in SECTORS
        )

    def clearance_ok(self):
        if not self.all_sectors_fresh():
            return (
                False,
                "INCOMPLETE LIDAR COVERAGE"
            )

        for name in SECTORS:
            distance = self.nearest(name)

            if distance is None:
                return (
                    False,
                    f"NO DATA: {name}"
                )

            if distance < MIN_TURN_CLEARANCE_CM:
                return (
                    False,
                    f"{name} TOO CLOSE: "
                    f"{distance:.1f} cm"
                )

        return True, "CLEAR"


def stop_motors():
    if robot is not None:
        robot.stop()


def main():
    global robot, lidar

    print("====================================")
    print("PAWVIGATE - DEMO 5")
    print("STAGE 2 - TRIAL 5")
    print("CORRECTED PHYSICAL RIGHT TURN")
    print("====================================")
    print("Front: Bottom-camera side")
    print("Target: 90 degrees clockwise")
    print("Turn speed:", TURN_SPEED_DPS, "DPS")
    print(
        "Minimum measured clearance:",
        MIN_TURN_CLEARANCE_CM,
        "cm"
    )
    print("Motors enabled:", ENABLE_MOTORS)
    print("------------------------------------")

    robot = easygopigo3.EasyGoPiGo3()
    robot.stop()

    i2c = busio.I2C(
        board.SCL,
        board.SDA
    )

    imu = adafruit_bno055.BNO055_I2C(i2c)

    print(
        "IMU calibration:",
        imu.calibration_status
    )

    lidar = serial.Serial(
        PORT,
        BAUD,
        timeout=0.03
    )

    lidar.reset_input_buffer()

    scanner = LidarScanner(lidar)

    print("Collecting initial LiDAR scan...")

    scan_start = time.monotonic()

    while time.monotonic() - scan_start < 3.0:
        scanner.update()
        time.sleep(0.005)

    for name in SECTORS:
        distance = scanner.nearest(name)

        if distance is None:
            print(f"{name:12s}: NO DATA")
        else:
            print(
                f"{name:12s}: {distance:.1f} cm"
            )

    safe, reason = scanner.clearance_ok()

    if not safe:
        print("------------------------------------")
        print("TURN CANCELLED:", reason)
        return

    initial_heading = get_heading(imu)

    if initial_heading is None:
        print("TURN CANCELLED: IMU UNAVAILABLE")
        return

    print("------------------------------------")
    print(
        f"Initial heading: "
        f"{initial_heading:.3f}"
    )
    print("Starting in 5 seconds...")

    # Continuously update LiDAR during countdown.
    for seconds in range(5, 0, -1):
        print(seconds)

        countdown_start = time.monotonic()

        while (
            time.monotonic() - countdown_start
            < 1.0
        ):
            scanner.update()
            time.sleep(0.005)

    scanner.update()

    safe, reason = scanner.clearance_ok()

    if not safe:
        print("TURN CANCELLED:", reason)
        return

    heading = get_heading(imu)

    if heading is None:
        print("TURN CANCELLED: IMU UNAVAILABLE")
        return

    turn_start_heading = heading

    target_heading = (
        turn_start_heading + TARGET_TURN_DEG
    ) % 360

    print("------------------------------------")
    print(
        f"Turn start heading: "
        f"{turn_start_heading:.3f}"
    )
    print(
        f"Target heading: "
        f"{target_heading:.3f}"
    )

    if not ENABLE_MOTORS:
        print("DRY RUN PASSED - MOTORS DISABLED")
        return

    # ==========================================
    # CORRECTED MOTOR POLARITY
    #
    # Trial 4:
    # LEFT  = -45
    # RIGHT = +45
    # Produced a LEFT turn.
    #
    # Trial 5:
    # LEFT  = +45
    # RIGHT = -45
    # Expected to produce a RIGHT turn.
    # ==========================================

    robot.set_motor_dps(
        robot.MOTOR_LEFT,
        TURN_SPEED_DPS
    )

    robot.set_motor_dps(
        robot.MOTOR_RIGHT,
        -TURN_SPEED_DPS
    )

    turn_start = time.monotonic()
    previous_heading = heading

    accumulated_turn = 0.0
    imu_failures = 0
    stop_reason = "UNKNOWN"

    print("------------------------------------")
    print("TURNING RIGHT...")

    while True:
        scanner.update()

        safe, reason = scanner.clearance_ok()

        if not safe:
            stop_reason = (
                "LIDAR SAFETY STOP: " + reason
            )
            break

        heading = get_heading(imu)

        if heading is None:
            imu_failures += 1

            if imu_failures >= MAX_IMU_FAILURES:
                stop_reason = "IMU DATA LOST"
                break

        else:
            imu_failures = 0

            change = angle_difference(
                previous_heading,
                heading
            )

            if abs(change) > 20:
                stop_reason = "IMU HEADING JUMP"
                break

            accumulated_turn += change
            previous_heading = heading

            print(
                f"Heading: {heading:7.2f} | "
                f"Turn: {accumulated_turn:7.2f}"
            )

            if accumulated_turn >= (
                TARGET_TURN_DEG
                - HEADING_TOLERANCE
            ):
                stop_reason = "TARGET HEADING REACHED"
                break

            if accumulated_turn < -15:
                stop_reason = "WRONG TURN DIRECTION"
                break

        if (
            time.monotonic() - turn_start
            > MAX_TURN_TIME
        ):
            stop_reason = "TURN TIMEOUT"
            break

        time.sleep(0.03)

    stop_motors()
    time.sleep(0.4)

    final_heading = get_heading(imu)

    print("------------------------------------")
    print("TURN RESULTS")
    print("------------------------------------")
    print("Stop reason:", stop_reason)
    print(
        "Accumulated moving turn:",
        round(accumulated_turn, 3),
        "degrees"
    )

    if final_heading is not None:
        print(
            "Final heading:",
            round(final_heading, 3)
        )

        net_turn = angle_difference(
            turn_start_heading,
            final_heading
        )

        print(
            "Net heading change:",
            round(net_turn, 3)
        )

        print(
            "Target error:",
            round(
                TARGET_TURN_DEG - net_turn,
                3
            ),
            "degrees"
        )

    print(
        "Valid LiDAR packets:",
        scanner.valid_packets
    )
    print(
        "Invalid LiDAR packets:",
        scanner.invalid_packets
    )
    print("MOTORS STOPPED")


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        print("\nINTERRUPTED BY USER")

    except Exception as error:
        print(
            "\nERROR:",
            type(error).__name__,
            str(error)
        )

    finally:
        stop_motors()

        if lidar is not None:
            lidar.close()

        print("SAFETY SHUTDOWN COMPLETE")