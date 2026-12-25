#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# Kill all existing mojo instances and remove stale socket
pkill -9 -f "^/usr/bin/mojo_service_manager" 2>/dev/null || true
rm -f /run/mojo/service_manager.sock
mkdir -p /run/mojo

# Start mojo_service_manager detached cleanly
nohup /usr/bin/mojo_service_manager >/tmp/mojo_service.log 2>&1 </dev/null &
sleep 4

echo "=== mojo processes running ==="
ps -eo pid,comm,args | grep mojo_service | grep -v grep
ls -la /run/mojo/

# Now restart ui cleanly so Chrome finds the socket immediately
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2

# Trigger udev rules so ElisTouchScreen has ID_INPUT_TOUCHSCREEN=1 before Chrome starts
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger --action=change /sys/class/input/event* 2>/dev/null || true
sleep 2

pkill -9 frecon 2>/dev/null || true
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1
sleep 14

echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== FINAL STATUS ==="
ps -eo pid,comm | grep -E "session_manager|chrome" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3

echo "=== Touch binding ==="
grep -h -E "touch_device_manager" /var/log/ui/ui.* 2>/dev/null | grep -E "Matched|Received device|Unmatched" | tail -n 10

echo "=== Pages ==="
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
