
import time
import math
import easygopigo3
import board
import busio
import adafruit_bno055

# ==========================================
# PAWVIGATE - MINI DEMO 5 BYPASS
# Fixed-distance navigation
# ==========================================

robot = easygopigo3.EasyGoPiGo3()

i2c = busio.I2C(board.SCL, board.SDA)
imu = adafruit_bno055.BNO055_I2C(i2c)

WHEEL_DIAMETER_CM = 6.65

DRIVE_DPS = 180
TURN_DPS = 45

DRIVE_TIMEOUT = 12
TURN_TIMEOUT = 15

def heading():
    value = imu.euler[0]

    if value is None:
        raise RuntimeError("IMU unavailable")

    return float(value) % 360


def angle_diff(a, b):
    return (b - a + 180) % 360 - 180


def drive_forward(distance_cm):
    print(f"\nFORWARD {distance_cm} CM")

    robot.stop()

    start_left = robot.get_motor_encoder(
        robot.MOTOR_LEFT
    )

    start_right = robot.get_motor_encoder(
        robot.MOTOR_RIGHT
    )

    start_time = time.monotonic()
    traveled = 0.0

    try:
        robot.set_motor_dps(
            robot.MOTOR_LEFT, -DRIVE_DPS
        )

        robot.set_motor_dps(
            robot.MOTOR_RIGHT, -DRIVE_DPS
        )

        while True:
            left = abs(
                robot.get_motor_encoder(
                    robot.MOTOR_LEFT
                ) - start_left
            )

            right = abs(
                robot.get_motor_encoder(
                    robot.MOTOR_RIGHT
                ) - start_right
            )

            average = (left + right) / 2

            traveled = (
                average / 360
                * math.pi
                * WHEEL_DIAMETER_CM
            )

            if traveled >= distance_cm:
                break

            if (
                time.monotonic() - start_time
                > DRIVE_TIMEOUT
            ):
                raise RuntimeError("DRIVE TIMEOUT")

            time.sleep(0.01)

    finally:
        robot.stop()

    print(
        f"Encoder distance: {traveled:.2f} cm"
    )

    time.sleep(0.4)


def turn(direction):
    print(f"\nTURN {direction} 90 DEGREES")

    robot.stop()

    start = heading()
    last = start
    accumulated = 0.0

    if direction == "RIGHT":
        left_dps = TURN_DPS
        right_dps = -TURN_DPS
        sign = 1

    else:
        left_dps = -TURN_DPS
        right_dps = TURN_DPS
        sign = -1

    start_time = time.monotonic()
    last_valid_time = start_time

    try:
        robot.set_motor_dps(
            robot.MOTOR_LEFT, left_dps
        )

        robot.set_motor_dps(
            robot.MOTOR_RIGHT, right_dps
        )

        while sign * accumulated < 85:
            current = heading()

            change = angle_diff(last, current)

            # Reject sudden IMU glitches
            if abs(change) <= 20:
                accumulated += change
                last = current
                last_valid_time = time.monotonic()

            if (
                time.monotonic() - last_valid_time
                > 0.5
            ):
                raise RuntimeError(
                    "IMU HEADING STALE"
                )

            if (
                time.monotonic() - start_time
                > TURN_TIMEOUT
            ):
                raise RuntimeError(
                    "TURN TIMEOUT"
                )

            time.sleep(0.02)

    finally:
        robot.stop()

    time.sleep(0.3)

    final = heading()
    measured = angle_diff(start, final)

    print(
        f"Measured turn: {measured:.2f} degrees"
    )

    if abs(measured - sign * 90) > 8:
        raise RuntimeError(
            "TURN ACCURACY FAILURE"
        )


try:
    robot.stop()

    print("================================")
    print("PAWVIGATE - MINI DEMO 5")
    print("FIXED-DISTANCE BYPASS TEST")
    print("================================")

    print("Drive speed:", DRIVE_DPS, "DPS")
    print("Turn speed:", TURN_DPS, "DPS")
    print("IMU calibration:", imu.calibration_status)

    print("\nStarting in 5 seconds...")

    for i in range(5, 0, -1):
        print(i)
        time.sleep(1)

    drive_forward(20)

    turn("RIGHT")

    drive_forward(30)

    turn("LEFT")

    drive_forward(40)

    turn("LEFT")

    drive_forward(40)

    turn("RIGHT")

    drive_forward(30)

    print("\n================================")
    print("MINI BYPASS COMPLETE")
    print("================================")

except KeyboardInterrupt:
    print("\nUSER INTERRUPTED")

except Exception as error:
    print("\nTEST ABORTED:", error)

finally:
    robot.stop()
    print("MOTORS STOPPED")
