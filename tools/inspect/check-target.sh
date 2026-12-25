set -eu
serial=${1:-${ELISH_SERIAL:-}}
fastboot=${FASTBOOT:-fastboot}
adb=${ADB:-adb}
if [ -z "$serial" ]; then
    serial=$("$fastboot" devices | awk 'NR==1 {print $1}')
fi
if [ -z "$serial" ]; then
    echo "No fastboot device found. Pass serial as argument 1 or set ELISH_SERIAL." >&2
    exit 1
fi
"$fastboot" -s "$serial" devices -l
"$fastboot" -s "$serial" getvar product 2>&1 | grep -q '^product: elish$'
"$fastboot" -s "$serial" getvar is-userspace 2>&1 | grep -q '^is-userspace: no$'
"$adb" -s "$serial" get-state 2>/dev/null || true
