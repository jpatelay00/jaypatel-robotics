
import easygopigo3
import time

# PAWVIGATE - PHYSICAL PRECISION TEST
# Front = bottom-camera side (away from caster ball)
# Forward = negative GoPiGo3 travel distance

robot = easygopigo3.EasyGoPiGo3()

DISTANCE_CM = 50
TURN_DEGREES = 90
SPEED_DPS = 100

try:
    robot.set_speed(SPEED_DPS)

    print("PAWVIGATE - PRECISION TEST 2")
    print("----------------------------")
    print("Front: Bottom-camera side")
    print("Target distance: 50 cm")
    print("Target turn: 90 degrees clockwise")

    print("Starting in 3 seconds...")
    time.sleep(3)

    robot.reset_encoders()

    # STEP 1: Move toward the bottom-camera side
    print("Moving forward 50 cm")
    robot.drive_cm(-DISTANCE_CM, blocking=True)

    robot.stop()
    time.sleep(1)

    # Record wheel encoder readings
    left = robot.get_motor_encoder(robot.MOTOR_LEFT)
    right = robot.get_motor_encoder(robot.MOTOR_RIGHT)

    print("Left encoder:", left)
    print("Right encoder:", right)

    # STEP 2: Turn 90 degrees
    # Standard GoPiGo3 positive turn convention
    print("Executing 90-degree turn")
    robot.turn_degrees(TURN_DEGREES, blocking=True)

    robot.stop()
    print("Precision test completed")

finally:
    robot.stop()
