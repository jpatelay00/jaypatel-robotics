
import time
import statistics
import serial

# ==========================================
# PAWVIGATE - DEMO 5
# STAGE 1: 360 DEGREE LIDAR SCAN
# CORRECTED PHYSICAL ORIENTATION
# ==========================================

PORT = "/dev/ttyUSB0"
BAUD = 230400

PACKET_SIZE = 47
HEADER = b"\x54\x2c"

MIN_CONFIDENCE = 20
SCAN_DURATION = 5.0

# Diagnostic threshold only.
# This does NOT authorize robot movement.
MIN_RIGHT_CLEARANCE = 60.0

# Corrected from physical box placement test.
#
# Robot front = bottom-camera side.
#
# Physical RIGHT corresponds to 0 degrees.
# Physical LEFT corresponds to 180 degrees.
# Physical FRONT corresponds to 270 degrees.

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

SECTOR_WIDTH = 15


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


def angular_distance(a, b):
    return abs(
        (a - b + 180) % 360 - 180
    )


def main():
    buffer = bytearray()

    readings = {
        name: []
        for name in SECTORS
    }

    valid_packets = 0
    invalid_packets = 0

    print("================================")
    print("PAWVIGATE - DEMO 5")
    print("360 DEGREE LIDAR SCAN")
    print("CORRECTED ORIENTATION")
    print("================================")
    print("Robot front: Bottom-camera side")
    print("Physical right: LiDAR 0 degrees")
    print("Physical left: LiDAR 180 degrees")
    print("Keep the robot stationary.")
    print(f"Scanning for {SCAN_DURATION} seconds")
    print("--------------------------------")

    lidar = None

    try:
        lidar = serial.Serial(
            PORT,
            BAUD,
            timeout=0.05
        )

        time.sleep(0.5)
        lidar.reset_input_buffer()

        start = time.monotonic()

        while time.monotonic() - start < SCAN_DURATION:
            buffer.extend(lidar.read(256))

            while len(buffer) >= PACKET_SIZE:
                pos = buffer.find(HEADER)

                if pos < 0:
                    buffer = buffer[-1:]
                    break

                del buffer[:pos]

                if len(buffer) < PACKET_SIZE:
                    break

                packet = bytes(buffer[:PACKET_SIZE])

                if crc8(packet[:46]) != packet[46]:
                    invalid_packets += 1
                    del buffer[0]
                    continue

                del buffer[:PACKET_SIZE]
                valid_packets += 1

                start_angle = int.from_bytes(
                    packet[4:6], "little"
                ) / 100.0

                end_angle = int.from_bytes(
                    packet[42:44], "little"
                ) / 100.0

                span = (
                    end_angle - start_angle
                ) % 360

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
                        if angular_distance(
                            angle, center
                        ) <= SECTOR_WIDTH:
                            readings[name].append(distance)

        print("SCAN RESULTS")
        print("--------------------------------")

        results = {}

        for name, values in readings.items():
            if values:
                nearest = min(values)
                median = statistics.median(values)

                results[name] = nearest

                print(
                    f"{name:12s} | "
                    f"Nearest: {nearest:6.1f} cm | "
                    f"Median: {median:6.1f} cm | "
                    f"Points: {len(values)}"
                )
            else:
                results[name] = None

                print(
                    f"{name:12s} | "
                    "NO VALID DATA"
                )

        print("--------------------------------")
        print("Valid packets:", valid_packets)
        print("Invalid packets:", invalid_packets)

        print("--------------------------------")
        print("RIGHT-SIDE CLEARANCE CHECK")
        print("--------------------------------")

        right = results["RIGHT"]
        front_right = results["FRONT_RIGHT"]
        rear_right = results["REAR_RIGHT"]

        if right is None:
            print("RIGHT: NO VALID DATA")
            print("STATUS: UNKNOWN - DO NOT MOVE")

        elif right < MIN_RIGHT_CLEARANCE:
            print(f"Right obstacle: {right:.1f} cm")
            print("STATUS: RIGHT SIDE TOO CLOSE")
            print("Robot must remain stationary.")

        else:
            print(f"Right obstacle: {right:.1f} cm")
            print("STATUS: RIGHT SECTOR ABOVE THRESHOLD")
            print("This is NOT full-path clearance.")

        if front_right is not None:
            print(
                f"Front-right: {front_right:.1f} cm"
            )

        if rear_right is not None:
            print(
                f"Rear-right: {rear_right:.1f} cm"
            )

        print("--------------------------------")
        print("SCAN COMPLETE")
        print("Motors were not commanded.")

    except KeyboardInterrupt:
        print("Scan interrupted")

    except serial.SerialException as error:
        print("LiDAR serial error:", error)

    finally:
        if lidar is not None:
            lidar.close()


if __name__ == "__main__":
    main()
