
import time
import math
import serial
from collections import deque

import board
import busio
import adafruit_bno055
import easygopigo3

# =====================================================
# PAWVIGATE - DEMO 5
# TRIAL 6 - WALL-AWARE BOX BYPASS
#
# Route:
#   Approach box
#   Turn right
#   Shift right
#   Turn left
#   Pass box
#   Turn left
#   Return to original route
#   Turn right
#
# Physical forward = negative motor DPS
# =====================================================

ENABLE_MOTORS = True


LIDAR_PORT = "/dev/ttyUSB0"
LIDAR_BAUD = 230400

ROBOT_WIDTH_CM = 25.0
ROBOT_LENGTH_CM = 25.0
WHEEL_DIAMETER_CM = 6.65

HALF_WIDTH = ROBOT_WIDTH_CM / 2.0
HALF_LENGTH = ROBOT_LENGTH_CM / 2.0

TURN_RADIUS = math.hypot(
    HALF_WIDTH,
    HALF_LENGTH
)

DRIVE_DPS = 110
TURN_DPS = 45

KP = 0.8
MAX_CORRECTION = 10.0

FRONT_STOP_CM = 36.0
SIDE_STOP_CM = 22.0

# Provisional safety allowance.
TURN_CLEARANCE_CM = TURN_RADIUS + 15.0

MAX_APPROACH_CM = 120.0
MAX_SHIFT_CM = 110.0
MAX_PASS_CM = 180.0
MAX_RETURN_CM = 120.0

MAX_DRIVE_SECONDS = 35.0
MAX_TURN_SECONDS = 15.0
MAX_COURSE_SECONDS = 180.0

# Heading glitch protection
MAX_HEADING_STEP = 20.0
MAX_HEADING_ERROR = 15.0
MAX_BAD_HEADING_SAMPLES = 3
MAX_HEADING_STALE_SECONDS = 0.5

# Box detection
BOX_PRESENT_CM = 80.0
BOX_ABSENT_CM = 110.0
EDGE_CONFIRM_SAMPLES = 8

# Footprint clearance
SIDE_CLEARANCE_CM = HALF_WIDTH + 10.0
CORNER_CLEARANCE_CM = HALF_LENGTH + 15.0

# Stop early if approaching the wall and
# the box has already disappeared from
# the monitored side.
WALL_APPROACH_CM = 45.0

# Minimum side clearance before returning
RETURN_SIDE_CLEARANCE_CM = 40.0

MIN_CONFIDENCE = 20
MAX_SCAN_AGE = 0.35
SECTOR_WIDTH = 15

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

robot = None
imu = None
lidar = None
scanner = None

stop_reason = "NOT STARTED"
course_start = None


def angle_difference(start, end):
    return (end - start + 180) % 360 - 180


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


def stop_motors():
    if robot is not None:
        robot.stop()


def abort(message):
    global stop_reason

    stop_reason = message
    stop_motors()
    raise RuntimeError(message)


def check_course_timeout():
    if course_start is not None:
        elapsed = time.monotonic() - course_start

        if elapsed > MAX_COURSE_SECONDS:
            abort("COURSE TIME LIMIT")


def get_raw_heading():
    try:
        euler = imu.euler

        if euler is None or euler[0] is None:
            return None

        value = float(euler[0])

        if not math.isfinite(value):
            return None

        return value % 360

    except (OSError, RuntimeError, ValueError):
        return None


class HeadingFilter:

    def __init__(self):
        self.last = None
        self.last_good_time = None
        self.bad_count = 0

    def read(self):
        raw = get_raw_heading()
        now = time.monotonic()

        if raw is None:
            self.bad_count += 1
            return self.fallback(now)

        if self.last is None:
            self.last = raw
            self.last_good_time = now
            return raw

        jump = abs(
            angle_difference(self.last, raw)
        )

        if jump > MAX_HEADING_STEP:
            self.bad_count += 1

            print(
                "IMU JUMP REJECTED:",
                round(jump, 2),
                "degrees"
            )

            return self.fallback(now)

        self.last = raw
        self.last_good_time = now
        self.bad_count = 0

        return raw

    def fallback(self, now):
        if self.bad_count >= MAX_BAD_HEADING_SAMPLES:
            abort("REPEATED IMU INVALID READINGS")

        if self.last_good_time is None:
            abort("IMU UNAVAILABLE")

        if (
            now - self.last_good_time
            > MAX_HEADING_STALE_SECONDS
        ):
            abort("IMU HEADING STALE")

        return self.last


heading_filter = HeadingFilter()


class LidarScanner:

    def __init__(self, connection):
        self.connection = connection
        self.buffer = bytearray()

        self.samples = {
            name: deque()
            for name in SECTORS
        }

        self.valid_packets = 0
        self.invalid_packets = 0

    def update(self):
        waiting = self.connection.in_waiting

        data = self.connection.read(
            min(max(waiting, 1), 2048)
        )

        self.buffer.extend(data)

        while len(self.buffer) >= 47:
            pos = self.buffer.find(b"\x54\x2c")

            if pos < 0:
                self.buffer = self.buffer[-1:]
                break

            del self.buffer[:pos]

            if len(self.buffer) < 47:
                break

            packet = bytes(self.buffer[:47])

            if crc8(packet[:46]) != packet[46]:
                self.invalid_packets += 1
                del self.buffer[0]
                continue

            del self.buffer[:47]
            self.valid_packets += 1

            start_angle = int.from_bytes(
                packet[4:6], "little"
            ) / 100.0

            end_angle = int.from_bytes(
                packet[42:44], "little"
            ) / 100.0

            span = (
                end_angle - start_angle
            ) % 360

            now = time.monotonic()

            for i in range(12):
                offset = 6 + i * 3

                angle = (
                    start_angle + span * i / 11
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
                    delta = abs(
                        (angle - center + 180)
                        % 360 - 180
                    )

                    if delta <= SECTOR_WIDTH:
                        self.samples[name].append(
                            (now, distance)
                        )

        cutoff = time.monotonic() - MAX_SCAN_AGE

        for values in self.samples.values():
            while values and values[0][0] < cutoff:
                values.popleft()

    def distance(self, name):
        values = [
            distance
            for _, distance in self.samples[name]
        ]

        if len(values) < 3:
            return None

        values.sort()

        index = max(
            0,
            int(len(values) * 0.10) - 1
        )

        return values[index]

    def refresh(self, seconds):
        end = time.monotonic() + seconds

        while time.monotonic() < end:
            self.update()
            time.sleep(0.005)

    def require(self, name):
        self.update()

        value = self.distance(name)

        if value is None:
            abort("LIDAR DATA LOST: " + name)

        return value

    def print_scan(self):
        self.refresh(0.5)

        for name in SECTORS:
            value = self.distance(name)

            if value is None:
                print(f"{name:12s}: NO DATA")
            else:
                print(
                    f"{name:12s}: {value:.1f} cm"
                )


def get_encoders():
    return (
        robot.get_motor_encoder(robot.MOTOR_LEFT),
        robot.get_motor_encoder(robot.MOTOR_RIGHT)
    )


def distance_from_encoders(start):
    current = get_encoders()

    left = abs(current[0] - start[0])
    right = abs(current[1] - start[1])

    average = (left + right) / 2.0

    return (
        average / 360.0
        * math.pi
        * WHEEL_DIAMETER_CM
    )


def forward_with_heading(target):
    current = heading_filter.read()

    error = angle_difference(
        current, target
    )

    if abs(error) > MAX_HEADING_ERROR:
        abort(
            "HEADING ERROR: "
            f"{error:.2f}"
        )

    correction = max(
        -MAX_CORRECTION,
        min(
            MAX_CORRECTION,
            KP * error
        )
    )

    robot.set_motor_dps(
        robot.MOTOR_LEFT,
        -(DRIVE_DPS - correction)
    )

    robot.set_motor_dps(
        robot.MOTOR_RIGHT,
        -(DRIVE_DPS + correction)
    )


def verify_turn_space():
    scanner.refresh(0.3)

    for name in SECTORS:
        distance = scanner.require(name)

        if distance < TURN_CLEARANCE_CM:
            abort(
                "TURN SPACE BLOCKED: "
                f"{name}={distance:.1f} cm"
            )


def turn_90(direction):
    check_course_timeout()

    print("--------------------------------")
    print("TURN:", direction)

    stop_motors()
    scanner.refresh(0.3)

    verify_turn_space()

    start_heading = heading_filter.read()
    sign = 1 if direction == "RIGHT" else -1

    if direction == "RIGHT":
        left_dps = TURN_DPS
        right_dps = -TURN_DPS
    else:
        left_dps = -TURN_DPS
        right_dps = TURN_DPS

    start_time = time.monotonic()
    last_heading = start_heading
    accumulated = 0.0

    try:
        while True:
            check_course_timeout()
            scanner.update()

            if (
                time.monotonic() - start_time
                > MAX_TURN_SECONDS
            ):
                abort("TURN TIMEOUT")

            current = heading_filter.read()

            delta = angle_difference(
                last_heading, current
            )

            accumulated += delta
            last_heading = current

            if sign * accumulated >= 85.0:
                break

            for name in SECTORS:
                distance = scanner.require(name)

                if distance < TURN_CLEARANCE_CM:
                    abort(
                        "TURN OBSTACLE: "
                        f"{name}={distance:.1f} cm"
                    )

            robot.set_motor_dps(
                robot.MOTOR_LEFT,
                left_dps
            )

            robot.set_motor_dps(
                robot.MOTOR_RIGHT,
                right_dps
            )

            time.sleep(0.02)

    finally:
        stop_motors()

    time.sleep(0.35)

    final_heading = heading_filter.read()

    measured = angle_difference(
        start_heading, final_heading
    )

    error = sign * 90.0 - measured

    print(
        "Measured turn:",
        round(measured, 3)
    )

    print(
        "Turn error:",
        round(error, 3)
    )

    if abs(error) > 8.0:
        abort("TURN ACCURACY FAILURE")


def continuous_drive(
    phase,
    stop_condition,
    max_distance,
    side_monitor=None
):
    check_course_timeout()

    print("--------------------------------")
    print("PHASE:", phase)

    scanner.refresh(0.3)

    target_heading = heading_filter.read()
    start_encoders = get_encoders()
    start_time = time.monotonic()

    last_print = 0.0

    try:
        while True:
            check_course_timeout()
            scanner.update()

            traveled = distance_from_encoders(
                start_encoders
            )

            front = scanner.require("FRONT")
            front_left = scanner.require("FRONT_LEFT")
            front_right = scanner.require("FRONT_RIGHT")

            side = None

            if side_monitor is not None:
                side = scanner.require(side_monitor)

            if stop_condition(
                traveled, front, side
            ):
                print("PHASE TARGET REACHED")
                break

            if traveled >= max_distance:
                abort(
                    phase + ": DISTANCE LIMIT"
                )

            if (
                time.monotonic() - start_time
                > MAX_DRIVE_SECONDS
            ):
                abort(
                    phase + ": TIME LIMIT"
                )

            if front <= FRONT_STOP_CM:
                abort(
                    phase
                    + ": FRONT OBSTACLE "
                    + f"{front:.1f} cm"
                )

            if min(
                front_left,
                front_right
            ) <= SIDE_STOP_CM:
                abort(
                    phase + ": DIAGONAL OBSTACLE"
                )

            if (
                side is not None
                and side <= SIDE_STOP_CM
            ):
                abort(
                    phase + ": SIDE OBSTACLE"
                )

            forward_with_heading(target_heading)

            now = time.monotonic()

            if now - last_print >= 0.5:
                print(
                    f"Travel={traveled:.1f} cm | "
                    f"Front={front:.1f} cm | "
                    f"Side={side}"
                )

                last_print = now

            time.sleep(0.025)

    finally:
        stop_motors()

    time.sleep(0.2)

    final_distance = distance_from_encoders(
        start_encoders
    )

    print(
        "Final phase travel:",
        round(final_distance, 2),
        "cm"
    )

    return final_distance


def approach_box():
    print("================================")
    print("PHASE 1 - APPROACH BOX")
    print("================================")

    def stop_condition(traveled, front, side):
        return front <= FRONT_STOP_CM + 3.0

    return continuous_drive(
        "APPROACH BOX",
        stop_condition,
        MAX_APPROACH_CM
    )


def shift_right():
    print("================================")
    print("PHASE 2 - SHIFT RIGHT")
    print("================================")

    turn_90("RIGHT")

    state = {
        "seen": False,
        "edge_count": 0,
        "edge_distance": None
    }

    def stop_condition(traveled, front, side):
        if side is None:
            return False

        if side < BOX_PRESENT_CM:
            state["seen"] = True

        if state["seen"]:
            if side > BOX_ABSENT_CM:
                state["edge_count"] += 1
            else:
                state["edge_count"] = 0

        if (
            state["edge_count"]
            >= EDGE_CONFIRM_SAMPLES
            and state["edge_distance"] is None
        ):
            state["edge_distance"] = traveled

            print(
                "BOX SIDE EDGE DETECTED:",
                round(traveled, 2),
                "cm"
            )

        if state["edge_distance"] is not None:
            if (
                traveled - state["edge_distance"]
                >= SIDE_CLEARANCE_CM
            ):
                return True

        return False

    return continuous_drive(
        "SHIFT RIGHT",
        stop_condition,
        MAX_SHIFT_CM,
        side_monitor="LEFT"
    )


def pass_box():
    print("================================")
    print("PHASE 3 - PASS BOX")
    print("================================")

    turn_90("LEFT")

    state = {
        "seen": False,
        "edge_count": 0,
        "edge_distance": None,
        "wall_stop": False
    }

    def stop_condition(traveled, front, side):
        if side is None:
            return False

        if side < BOX_PRESENT_CM:
            state["seen"] = True

        if state["seen"]:
            if side > BOX_ABSENT_CM:
                state["edge_count"] += 1
            else:
                state["edge_count"] = 0

        if (
            state["edge_count"]
            >= EDGE_CONFIRM_SAMPLES
            and state["edge_distance"] is None
        ):
            state["edge_distance"] = traveled

            print(
                "BOX FAR EDGE DETECTED:",
                round(traveled, 2),
                "cm"
            )

        if state["edge_distance"] is not None:
            extra = traveled - state["edge_distance"]

            if extra >= CORNER_CLEARANCE_CM:
                return True

            # Wall-aware fallback:
            # Stop before hitting the wall, but
            # do not claim corner clearance.
            if front <= WALL_APPROACH_CM:
                state["wall_stop"] = True

                print(
                    "WALL LIMIT REACHED BEFORE "
                    "FULL CORNER CLEARANCE"
                )

                return True

        return False

    distance = continuous_drive(
        "PASS BOX",
        stop_condition,
        MAX_PASS_CM,
        side_monitor="LEFT"
    )

    if state["wall_stop"]:
        # Important: a wall-limited stop does not
        # prove that the box has been cleared.
        # Do not attempt the left turn here.
        abort(
            "INSUFFICIENT SPACE BETWEEN "
            "BOX AND WALL FOR SAFE RETURN"
        )

    return distance


def return_to_route(shift_distance):
    print("================================")
    print("PHASE 4 - RETURN TO ROUTE")
    print("================================")

    scanner.refresh(0.4)

    left = scanner.require("LEFT")
    front = scanner.require("FRONT")

    print(
        "Left clearance:",
        round(left, 2),
        "cm"
    )

    print(
        "Front clearance:",
        round(front, 2),
        "cm"
    )

    if left < RETURN_SIDE_CLEARANCE_CM:
        abort(
            "RETURN ROUTE BLOCKED ON LEFT"
        )

    if front < TURN_CLEARANCE_CM:
        abort(
            "INSUFFICIENT FRONT TURN SPACE"
        )

    turn_90("LEFT")

    def stop_condition(traveled, front, side):
        return traveled >= shift_distance

    distance = continuous_drive(
        "RETURN TO ROUTE",
        stop_condition,
        min(
            MAX_RETURN_CM,
            shift_distance + 10.0
        )
    )

    turn_90("RIGHT")

    return distance


def main():
    global robot, imu, lidar, scanner
    global course_start, stop_reason

    print("================================")
    print("PAWVIGATE - DEMO 5")
    print("TRIAL 6 - WALL-AWARE BOX BYPASS")
    print("================================")

    print(
        "Robot footprint:",
        ROBOT_WIDTH_CM,
        "x",
        ROBOT_LENGTH_CM,
        "cm"
    )

    print("Drive speed:", DRIVE_DPS, "DPS")
    print("Motors enabled:", ENABLE_MOTORS)

    robot = easygopigo3.EasyGoPiGo3()
    stop_motors()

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
        LIDAR_PORT,
        LIDAR_BAUD,
        timeout=0.03
    )

    lidar.reset_input_buffer()
    scanner = LidarScanner(lidar)

    print("Collecting initial scan...")
    scanner.refresh(3.0)
    scanner.print_scan()

    print(
        "Initial heading:",
        heading_filter.read()
    )

    print("--------------------------------")
    print("Starting in 5 seconds...")

    for count in range(5, 0, -1):
        print(count)
        scanner.refresh(1.0)

    if not ENABLE_MOTORS:
        stop_reason = "DRY RUN COMPLETE"
        print("DRY RUN COMPLETE")
        print("NO MOTOR MOVEMENT")
        return

    course_start = time.monotonic()
    stop_reason = "RUNNING"

    approach_box()

    shift_distance = shift_right()

    pass_box()

    return_to_route(shift_distance)

    stop_reason = "COURSE COMPLETE"

    print("================================")
    print("AUTONOMOUS BOX BYPASS COMPLETE")
    print("================================")


if __name__ == "__main__":
    try:
        main()

    except KeyboardInterrupt:
        stop_reason = "USER INTERRUPTED"
        print("USER INTERRUPTED")

    except Exception as error:
        print(
            "TEST ABORTED:",
            type(error).__name__,
            str(error)
        )

    finally:
        stop_motors()

        if scanner is not None:
            print(
                "Valid LiDAR packets:",
                scanner.valid_packets
            )

            print(
                "Invalid LiDAR packets:",
                scanner.invalid_packets
            )

        print("Stop reason:", stop_reason)
        print("MOTORS STOPPED")

        if lidar is not None:
            lidar.close()

        print("SAFETY SHUTDOWN COMPLETE")
