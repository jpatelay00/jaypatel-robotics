
import easygopigo3
import time

print("Initializing Pawvigate...")

robot = easygopigo3.EasyGoPiGo3()

try:
    robot.set_speed(100)

    print("Starting motor test")
    robot.forward()

    time.sleep(0.5)

    print("Stopping motors")
    robot.stop()

    print("Test completed successfully")

finally:
    robot.stop()
