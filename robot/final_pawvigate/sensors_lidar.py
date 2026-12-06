"""STL-19P custom LiDAR helpers (NEW module for final_pawvigate). Not RPLIDAR."""

from __future__ import annotations

import statistics
import time
from collections import deque

import serial

HEADER = b"\x54\x2c"
PACKET_SIZE = 47
DEFAULT_PORT = "/dev/ttyUSB0"
DEFAULT_BAUD = 230400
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
    "FRONT_LEFT": 225,
}


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x4D) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


class LidarScanner:
    def __init__(self, port: str = DEFAULT_PORT, baud: int = DEFAULT_BAUD) -> None:
        self.connection = serial.Serial(port, baud, timeout=0.05)
        time.sleep(0.2)
        self.connection.reset_input_buffer()
        self.buffer = bytearray()
        self.samples = {name: deque() for name in SECTORS}
        self.valid_packets = 0
        self.invalid_packets = 0

    def close(self) -> None:
        self.connection.close()

    def update(self) -> None:
        waiting = self.connection.in_waiting
        data = self.connection.read(min(max(waiting, 1), 2048))
        self.buffer.extend(data)

        while len(self.buffer) >= PACKET_SIZE:
            pos = self.buffer.find(HEADER)
            if pos < 0:
                self.buffer = self.buffer[-1:]
                break
            if pos > 0:
                del self.buffer[:pos]
            if len(self.buffer) < PACKET_SIZE:
                break

            packet = bytes(self.buffer[:PACKET_SIZE])
            if crc8(packet[:46]) != packet[46]:
                self.invalid_packets += 1
                del self.buffer[0]
                continue

            del self.buffer[:PACKET_SIZE]
            self.valid_packets += 1
            now = time.monotonic()

            start_angle = int.from_bytes(packet[4:6], "little") / 100.0
            end_angle = int.from_bytes(packet[42:44], "little") / 100.0
            span = (end_angle - start_angle) % 360.0

            for i in range(12):
                offset = 6 + i * 3
                angle = (start_angle + span * i / 11.0) % 360.0
                distance = int.from_bytes(packet[offset : offset + 2], "little") / 10.0
                confidence = packet[offset + 2]
                if not (5 <= distance <= 1200 and confidence >= MIN_CONFIDENCE):
                    continue
                for name, center in SECTORS.items():
                    delta = abs((angle - center + 180) % 360 - 180)
                    if delta <= SECTOR_WIDTH:
                        self.samples[name].append((now, distance))

        cutoff = time.monotonic() - MAX_SCAN_AGE
        for values in self.samples.values():
            while values and values[0][0] < cutoff:
                values.popleft()

    def distance(self, name: str):
        values = [d for _, d in self.samples[name]]
        if len(values) < 3:
            return None
        values.sort()
        index = max(0, int(len(values) * 0.10) - 1)
        return values[index]

    def forward_median(self):
        values = [d for _, d in self.samples["FRONT"]]
        if len(values) < 3:
            return None
        return statistics.median(values)

    def refresh(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.update()
            time.sleep(0.005)

    def last_sample_age(self, name: str = "FRONT"):
        if not self.samples[name]:
            return None
        return time.monotonic() - self.samples[name][-1][0]
