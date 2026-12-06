import time
import math
import easygopigo3
from sensors_imu import open_imu, angle_difference

SPEED = 90
TARGET_CM = 20
TIMEOUT = 8
WHEEL_DIAMETER = 6.65

robot = easygopigo3.EasyGoPiGo3()

try:
    robot.stop()
    imu, heading_filter = open_imu()

    print("PAWVIGATE - STRAIGHT DIAGNOSTIC")
    print("Calibration:", imu.calibration_status)
    print("Starting in 5 seconds...")
    time.sleep(5)

    robot.reset_encoders()

    start_left = robot.get_motor_encoder(robot.MOTOR_LEFT)
    start_right = robot.get_motor_encoder(robot.MOTOR_RIGHT)

    initial_heading = heading_filter.read()

    if initial_heading is None:
        raise RuntimeError("IMU unavailable")

    print("Initial heading:", initial_heading)
    print("Starting movement")

    start = time.monotonic()

    robot.set_motor_dps(robot.MOTOR_LEFT, -SPEED)
    robot.set_motor_dps(robot.MOTOR_RIGHT, -SPEED)

    while True:
        elapsed = time.monotonic() - start

        left = robot.get_motor_encoder(robot.MOTOR_LEFT)
        right = robot.get_motor_encoder(robot.MOTOR_RIGHT)

        distance = (
            (abs(left - start_left) +
             abs(right - start_right)) / 2
        ) * math.pi * WHEEL_DIAMETER / 360

        heading = heading_filter.read()

        if heading is None:
            print("IMU DATA LOST")
            break

        drift = angle_difference(initial_heading, heading)

        print(
            f"Time={elapsed:.2f}s | "
            f"L={left} | R={right} | "
            f"Distance={distance:.2f}cm | "
            f"Heading={heading:.2f} | "
            f"Drift={drift:.2f}",
            flush=True
        )

        if abs(drift) > 15:
            print("EXCESSIVE HEADING DRIFT")
            break

        if distance >= TARGET_CM:
            print("TARGET REACHED")
            break

        if elapsed >= TIMEOUT:
            print("TIMEOUT")
            break

        time.sleep(0.1)

finally:
    robot.stop()
    print("MOTORS STOPPED")

    time.sleep(1)

    print("Final IMU heading:", imu.euler[0])
    print("Final calibration:", imu.calibration_status)
