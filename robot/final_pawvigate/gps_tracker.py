
import argparse
import csv
import math
import threading
import time
from datetime import datetime
from pathlib import Path

import serial
import pynmea2
from flask import Flask, jsonify, render_template

parser = argparse.ArgumentParser()
parser.add_argument("--simulate", action="store_true")
parser.add_argument("--port", default="/dev/serial/by-id/usb-u-blox_AG_-_www.u-blox.com_u-blox_7_-_GPS_GNSS_Receiver-if00")
parser.add_argument("--baud", type=int, default=9600)
args = parser.parse_args()

app = Flask(__name__)
lock = threading.Lock()

state = {
    "mode": "SIMULATION" if args.simulate else "LIVE",
    "connected": False,
    "latitude": None,
    "longitude": None,
    "satellites_used": 0,
    "satellites_in_view": 0,
    "fix_quality": 0,
    "hdop": None,
    "altitude": None,
    "valid": False,
    "last_message": None,
    "last_fix": None,
    "messages": 0,
    "valid_fixes": 0,
    "error": None
}

trajectory = []

log_dir = Path(__file__).resolve().parent / "logs"
log_dir.mkdir(exist_ok=True)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
mode = "simulation" if args.simulate else "live"
log_path = log_dir / f"gps_{mode}_{timestamp}.csv"

fields = [
    "timestamp",
    "mode",
    "latitude",
    "longitude",
    "satellites_used",
    "satellites_in_view",
    "fix_quality",
    "hdop",
    "altitude",
    "valid"
]


def record_position(writer, log_file):
    row = {
        "timestamp": datetime.now().astimezone().isoformat()
    }

    for field in fields[1:]:
        row[field] = state[field]

    writer.writerow(row)
    log_file.flush()

    if state["valid"]:
        point = [
            state["latitude"],
            state["longitude"]
        ]

        trajectory.append(point)

        if len(trajectory) > 5000:
            trajectory.pop(0)

        state["valid_fixes"] += 1
        state["last_fix"] = time.monotonic()


def optional_float(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def read_gps():
    with open(log_path, "w", newline="") as log_file:
        writer = csv.DictWriter(log_file, fieldnames=fields)
        writer.writeheader()

        while True:
            try:
                print(f"Opening GPS: {args.port}", flush=True)

                with serial.Serial(
                    args.port,
                    args.baud,
                    timeout=1,
                    exclusive=True
                ) as gps:

                    with lock:
                        state["connected"] = True
                        state["error"] = None

                    while True:
                        raw = gps.readline().decode(
                            "ascii", errors="ignore"
                        ).strip()

                        if not raw.startswith("$"):
                            continue

                        try:
                            msg = pynmea2.parse(raw, check=True)
                        except (pynmea2.ParseError, ValueError):
                            continue

                        with lock:
                            state["messages"] += 1
                            state["last_message"] = time.monotonic()

                            if msg.sentence_type == "GSV":
                                state["satellites_in_view"] = int(
                                    msg.num_sv_in_view or 0
                                )

                            elif msg.sentence_type == "GGA":
                                quality = int(msg.gps_qual or 0)

                                state["fix_quality"] = quality
                                state["satellites_used"] = int(
                                    msg.num_sats or 0
                                )

                                state["hdop"] = (
                                    optional_float(msg.horizontal_dil)
                                    if quality > 0 else None
                                )

                                valid = (
                                    quality in (1, 2, 4, 5)
                                    and bool(msg.lat)
                                    and bool(msg.lon)
                                    and msg.lat_dir in ("N", "S")
                                    and msg.lon_dir in ("E", "W")
                                )

                                lat = msg.latitude if valid else None
                                lon = msg.longitude if valid else None

                                valid = (
                                    valid
                                    and -90 <= lat <= 90
                                    and -180 <= lon <= 180
                                )

                                state["valid"] = bool(valid)
                                state["latitude"] = lat if valid else None
                                state["longitude"] = lon if valid else None
                                state["altitude"] = (
                                    optional_float(msg.altitude)
                                    if valid else None
                                )

                                record_position(writer, log_file)

                                if valid:
                                    print(
                                        f"GPS FIX: {lat:.7f}, {lon:.7f} "
                                        f"| Satellites: {state['satellites_used']} "
                                        f"| HDOP: {state['hdop']}",
                                        flush=True
                                    )
                                else:
                                    print(
                                        "WAITING FOR GPS FIX "
                                        f"| Satellites in view: "
                                        f"{state['satellites_in_view']}",
                                        flush=True
                                    )

            except (serial.SerialException, OSError, ValueError) as error:
                with lock:
                    state["connected"] = False
                    state["valid"] = False
                    state["latitude"] = None
                    state["longitude"] = None
                    state["error"] = str(error)

                print(f"GPS error: {error}", flush=True)
                time.sleep(2)


def simulate_gps():
    # Synthetic coordinates for software testing only.
    base_lat = 33.7530
    base_lon = -84.3860
    step = 0

    with open(log_path, "w", newline="") as log_file:
        writer = csv.DictWriter(log_file, fieldnames=fields)
        writer.writeheader()

        while True:
            with lock:
                state.update({
                    "connected": True,
                    "latitude": base_lat + step * 0.000005,
                    "longitude": base_lon + step * 0.000002,
                    "satellites_used": 8,
                    "satellites_in_view": 12,
                    "fix_quality": 1,
                    "hdop": 1.4,
                    "altitude": 300.0,
                    "valid": True,
                    "last_message": time.monotonic()
                })

                state["messages"] += 1
                record_position(writer, log_file)

            step += 1
            time.sleep(1)


@app.route("/")
def index():
    return render_template("gps_map.html")


@app.route("/api/gps")
def gps_data():
    with lock:
        result = dict(state)
        now = time.monotonic()

        last_fix = state["last_fix"]
        last_message = state["last_message"]

        result["fix_age"] = (
            round(now - last_fix, 1)
            if last_fix is not None else None
        )

        result["message_age"] = (
            round(now - last_message, 1)
            if last_message is not None else None
        )

        result["stale"] = (
            last_fix is None or now - last_fix > 5
        )

        if result["stale"] or not state["connected"]:
            result["valid"] = False
            result["latitude"] = None
            result["longitude"] = None

        result["trajectory"] = list(trajectory)
        result["log_file"] = log_path.name

    return jsonify(result)


if __name__ == "__main__":
    print("=" * 50)
    print("PAWVIGATE GPS TRACKING SYSTEM")
    print(f"Mode: {state['mode']}")
    print(f"Log: {log_path}")
    print("Dashboard: http://127.0.0.1:5000")
    print("Motors: NOT USED")
    print("=" * 50)

    worker = threading.Thread(
        target=simulate_gps if args.simulate else read_gps,
        daemon=True
    )

    worker.start()

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False,
        use_reloader=False
    )
