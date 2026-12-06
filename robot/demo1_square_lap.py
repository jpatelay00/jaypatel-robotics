
import time
import easygopigo3

# ==========================================
# PAWVIGATE - DEMO 1
# SQUARE NAVIGATION - RECORDING VERSION
# ==========================================

SIDE_LENGTH_CM = 50
TURN_DEGREES = 90
MOTOR_SPEED = 120

# Physical front = bottom-camera side
# Negative drive distance moves physically forward.
# Positive turn angle produces a physical right turn
# based on the previous test.

robot = easygopigo3.EasyGoPiGo3()


def main():
    print("================================")
    print("PAWVIGATE - DEMO 1 SQUARE NAVIGATION")
    print("================================")
    print("Square size: 50 x 50 cm")
    print("Motor speed:", MOTOR_SPEED, "DPS")
    print("Sides: 4")
    print("Turn per corner: 90 degrees RIGHT")
    print("--------------------------------")

    robot.set_speed(MOTOR_SPEED)
    robot.stop()

    try:
        # Reset encoders for this trial
        robot.reset_encoders()

        for side in range(1, 5):
            print("\n--------------------------------")
            print(f"SIDE {side}/4")
            print("--------------------------------")

            print("Driving forward 50 cm")

            # Negative distance = physical forward
            robot.drive_cm(
                -SIDE_LENGTH_CM,
                blocking=True
            )

            robot.stop()

            left, right = robot.read_encoders()

            print("Left encoder:", round(left))
            print("Right encoder:", round(right))

            time.sleep(0.5)

            print("Turning RIGHT 90 degrees")

            # Corrected direction:
            # Positive angle = physical right turn
            robot.turn_degrees(
                TURN_DEGREES,
                blocking=True
            )

            robot.stop()

            time.sleep(0.5)

        print("\n================================")
        print("SQUARE LAP COMPLETED")
        print("================================")
        print("Total commanded distance: 200 cm")
        print("Total commanded rotation: 360 degrees RIGHT")
        print("Motor speed:", MOTOR_SPEED, "DPS")

        left, right = robot.read_encoders()

        print("Final left encoder:", round(left))
        print("Final right encoder:", round(right))

    except KeyboardInterrupt:
        print("\nMANUAL STOP")

    except Exception as error:
        print("ERROR:", error)

    finally:
        robot.stop()
        print("MOTORS STOPPED")
        print("DEMO 1 TEST COMPLETE")


if __name__ == "__main__":
    main()
