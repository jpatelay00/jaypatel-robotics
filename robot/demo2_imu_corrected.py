
import time
import math
import easygopigo3
import board
import busio
import adafruit_bno055

robot = easygopigo3.EasyGoPiGo3()
i2c = busio.I2C(board.SCL, board.SDA)
imu = adafruit_bno055.BNO055_I2C(i2c)

TOLERANCE = 3.0
MAX_FINAL_CORRECTION = 10.0
CORRECTION_TIMEOUT = 3.0

def get_heading():
    readings = []

    for _ in range(5):
        euler = imu.euler
        if euler is not None and euler[0] is not None:
            readings.append(float(euler[0]))
        time.sleep(0.15)

    if not readings:
        raise RuntimeError("No valid IMU readings")

    x = sum(math.cos(math.radians(h)) for h in readings)
    y = sum(math.sin(math.radians(h)) for h in readings)

    return math.degrees(math.atan2(y, x)) % 360

def angle_difference(start, end):
    return (end - start + 180) % 360 - 180

def safe_final_correction(command):
    print("Final correction command:",
          round(command, 3), flush=True)

    robot.set_speed(100)

    # Nonblocking movement
    robot.turn_degrees(command, blocking=False)

    start_time = time.monotonic()

    while time.monotonic() - start_time < CORRECTION_TIMEOUT:
        time.sleep(0.05)

    robot.stop()
    print("Correction motors stopped", flush=True)

try:
    robot.set_speed(100)

    print("================================")
    print("PAWVIGATE - IMU FINAL CORRECTION")
    print("================================")
    print("Calibration:", imu.calibration_status)
    print("Starting in 5 seconds...", flush=True)

    time.sleep(5)

    initial = get_heading()
    print("Initial heading:", round(initial, 3))

    for turn in range(1, 5):
        target = (initial + turn * 90) % 360

        print("----------------------------")
        print("TURN", turn, "OF 4")
        print("Target heading:", round(target, 3))

        robot.turn_degrees(90, blocking=True)
        robot.stop()

        time.sleep(2)

        current = get_heading()
        error = angle_difference(current, target)

        print("Measured heading:", round(current, 3))
        print("Heading error:", round(error, 3))

    print("----------------------------")
    print("FINAL HEADING CORRECTION")

    current = get_heading()
    error = angle_difference(current, initial)

    print("Error before correction:", round(error, 3))

    if abs(error) > TOLERANCE:
        command = max(
            -MAX_FINAL_CORRECTION,
            min(MAX_FINAL_CORRECTION, error)
        )

        safe_final_correction(command)
        time.sleep(2)
    else:
        print("Already within tolerance")

    final = get_heading()
    final_error = angle_difference(final, initial)

    print("----------------------------")
    print("FINAL RESULTS")
    print("Initial heading:", round(initial, 3))
    print("Final heading:", round(final, 3))
    print("Final heading error:", round(final_error, 3))
    print("Calibration:", imu.calibration_status)

    if abs(final_error) <= TOLERANCE:
        print("RESULT: WITHIN 3 DEGREE TOLERANCE")
    else:
        print("RESULT: OUTSIDE TOLERANCE")

finally:
    robot.stop()
    print("Motors stopped")
