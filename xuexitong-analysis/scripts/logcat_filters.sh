#!/usr/bin/env bash
# logcat_filters.sh — Module 2.2 logcat / Binder capture rules
#
# Usage:
#   ./logcat_filters.sh            # default: service dispatch + app tags
#   ./logcat_filters.sh binder     # Binder / system_server dispatch only
#   ./logcat_filters.sh app        # only the Xuexitong process
#   ./logcat_filters.sh crypto     # crypto / okhttp / risk upload tags
set -euo pipefail

SERIAL="${SERIAL:-}"          # optional: adb -s $SERIAL
ADB=(adb)
[ -n "$SERIAL" ] && ADB+=( -s "$SERIAL" )

PKG="com.chaoxing.mobile"

case "${1:-all}" in
  binder)
    # Binder transactions + the system services we care about
    "${ADB[@]}" logcat -v threadtime | grep -E \
      "Binder|servicemanager|SystemServer|LocationManagerService|\
ActivityManagerService|PackageManagerService|WifiService|PowerManagerService|\
TelephonyRegistry|IPackageManager|RiskStub|chaoxing"
    ;;
  app)
    # everything the app itself logs (needs the pid once the app runs)
    PID=$("${ADB[@]}" shell pidof -s "$PKG" | tr -d '\r' || true)
    [ -z "$PID" ] && { echo "start the app first: $PKG"; exit 1; }
    "${ADB[@]}" logcat -v threadtime --pid="$PID"
    ;;
  crypto)
    # encryption / upload pipeline signals
    "${ADB[@]}" logcat -v threadtime | grep -Ei \
      "okhttp|retrofit|cipher|encrypt|sign|token|upload|risk|mqtt|HTTPS?/"
    ;;
  all|*)
    # combined default rule (Binder dispatch + app + risk tags)
    "${ADB[@]}" logcat -v threadtime | grep -E \
      "Binder|servicemanager|LocationManagerService|ActivityManager|\
PackageManager|WifiService|RiskStub|chaoxing|frida|checkMagisk|checkfrida"
    ;;
esac
