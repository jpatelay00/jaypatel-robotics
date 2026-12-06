#!/usr/bin/env bash
# Safe non-moving sensor bring-up runner. Never enables motors.
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${PAWVIGATE_PY:-/home/pawvigate/pawvigate-env/bin/python}"
LOG_DIR="$DIR/logs"
mkdir -p "$LOG_DIR" "$DIR/captures"
STAMP="$(date +%Y%m%d_%H%M%S)"
SUMMARY="$LOG_DIR/bringup_summary_${STAMP}.txt"

{
  echo "checkpoint3 sensor bring-up $STAMP"
  echo "python=$PY"
  echo
} | tee "$SUMMARY"

run_one() {
  local name="$1"
  shift
  echo "===== $name =====" | tee -a "$SUMMARY"
  set +e
  "$PY" "$@" 2>&1 | tee -a "$SUMMARY"
  local rc=${PIPESTATUS[0]}
  set -e
  echo "EXIT_$name=$rc" | tee -a "$SUMMARY"
  echo | tee -a "$SUMMARY"
  return 0
}

run_one IMU "$DIR/bringup_imu_bno055.py" --seconds 5
run_one LIDAR "$DIR/bringup_lidar_stl19p.py" --seconds 4
run_one GPS "$DIR/bringup_gps.py" --seconds 4
run_one FRONT_CAM "$DIR/bringup_front_usb_camera.py"
run_one GROUND_CAM "$DIR/bringup_ground_csi_camera.py"

echo "Summary written to $SUMMARY"
