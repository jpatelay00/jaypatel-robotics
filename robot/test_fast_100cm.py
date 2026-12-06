
import time
import math
import easygopigo3

# PAWVIGATE - FAST 100 CM TEST

robot = easygopigo3.EasyGoPiGo3()

DISTANCE_CM = 100
SPEED_DPS = 450
WHEEL_DIAMETER_CM = 6.65
TIMEOUT = 15

try:
    robot.stop()

    start_left = robot.get_motor_encoder(robot.MOTOR_LEFT)
    start_right = robot.get_motor_encoder(robot.MOTOR_RIGHT)

    print("================================")
    print("PAWVIGATE - FAST 100 CM TEST")
    print("================================")
    print("Target distance: 100 cm")
    print("Motor speed: 450 DPS")
    print("Forward: Bottom-camera side")
    print("Starting in 5 seconds...")

    for i in range(5, 0, -1):
        print(i)
        time.sleep(1)

    start_time = time.monotonic()
    traveled_cm = 0.0

    # Negative motor direction = physical forward
    robot.set_motor_dps(robot.MOTOR_LEFT, -SPEED_DPS)
    robot.set_motor_dps(robot.MOTOR_RIGHT, -SPEED_DPS)

    while True:
        left = abs(
            robot.get_motor_encoder(robot.MOTOR_LEFT) - start_left
        )
        right = abs(
            robot.get_motor_encoder(robot.MOTOR_RIGHT) - start_right
        )

        average_degrees = (left + right) / 2

        traveled_cm = (
            average_degrees / 360
        ) * math.pi * WHEEL_DIAMETER_CM

        if traveled_cm >= DISTANCE_CM:
            print("TARGET REACHED")
            break

        if time.monotonic() - start_time > TIMEOUT:
            print("TIMEOUT - STOPPING")
            break

        time.sleep(0.01)

    robot.stop()
    time.sleep(0.3)

    print("--------------------------------")
    print(f"Encoder distance: {traveled_cm:.2f} cm")
    print("TEST COMPLETE")

except KeyboardInterrupt:
    print("TEST INTERRUPTED")

finally:
    robot.stop()
    print("MOTORS STOPPED")
