
import time
import math
import easygopigo3
import board
import busio
import adafruit_bno055

# ==========================================
# PAWVIGATE - 10 CM SQUARE LAP
# ==========================================

robot = easygopigo3.EasyGoPiGo3()

i2c = busio.I2C(board.SCL, board.SDA)
imu = adafruit_bno055.BNO055_I2C(i2c)

SIDE_CM = 40.0
DRIVE_DPS = 180
TURN_DPS = 45
WHEEL_DIAMETER_CM = 6.65

DRIVE_TIMEOUT = 6.0
TURN_TIMEOUT = 12.0

def heading():
    value = imu.euler[0]
    if value is None:
        raise RuntimeError("IMU heading unavailable")
    return float(value) % 360

def angle_diff(a, b):
    return (b - a + 180) % 360 - 180

def drive_forward(distance_cm):
    start_left = robot.get_motor_encoder(robot.MOTOR_LEFT)
    start_right = robot.get_motor_encoder(robot.MOTOR_RIGHT)

    start_time = time.monotonic()

    robot.set_motor_dps(robot.MOTOR_LEFT, -DRIVE_DPS)
    robot.set_motor_dps(robot.MOTOR_RIGHT, -DRIVE_DPS)

    try:
        while True:
            left = abs(
                robot.get_motor_encoder(robot.MOTOR_LEFT) - start_left
            )
            right = abs(
                robot.get_motor_encoder(robot.MOTOR_RIGHT) - start_right
            )

            traveled = (
                ((left + right) / 2) / 360
                * math.pi * WHEEL_DIAMETER_CM
            )

            if traveled >= distance_cm:
                break

            if time.monotonic() - start_time > DRIVE_TIMEOUT:
                raise RuntimeError("Drive timeout")

            time.sleep(0.01)

    finally:
        robot.stop()

    print(f"Encoder distance: {traveled:.2f} cm")
    time.sleep(0.4)

def turn_right_90():
    start = heading()
    last = start
    accumulated = 0.0
    start_time = time.monotonic()

    robot.set_motor_dps(robot.MOTOR_LEFT, TURN_DPS)
    robot.set_motor_dps(robot.MOTOR_RIGHT, -TURN_DPS)

    try:
        while accumulated < 85.0:
            current = heading()
            change = angle_diff(last, current)

            # Reject sudden IMU glitches
            if abs(change) <= 20.0:
                accumulated += change
                last = current

            if time.monotonic() - start_time > TURN_TIMEOUT:
                raise RuntimeError("Turn timeout")

            time.sleep(0.02)

    finally:
        robot.stop()

    time.sleep(0.3)
    final = heading()

    print(f"Measured turn: {angle_diff(start, final):.2f} degrees")

try:
    robot.stop()

    print("================================")
    print("PAWVIGATE - 10 CM SQUARE LAP")
    print("================================")
    print("Four 10 cm sides")
    print("Four right turns")
    print("Starting in 5 seconds...")

    for i in range(5, 0, -1):
        print(i)
        time.sleep(1)

    for side in range(1, 5):
        print(f"\nSIDE {side}/4")
        drive_forward(SIDE_CM)

        print("Turning right 90 degrees")
        turn_right_90()

    print("\nSQUARE LAP COMPLETE")
    print("Total commanded straight distance: 40 cm")

except KeyboardInterrupt:
    print("TEST INTERRUPTED")

except Exception as error:
    print("TEST ABORTED:", error)

finally:
    robot.stop()
    print("MOTORS STOPPED")
