export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ps -eo pid,args | grep mojo_service | grep -v grep
ls -la /run/mojo/

# Stop ui & frecon cleanly
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 2
pkill -9 frecon 2>/dev/null || true

# Ensure mojo_service_manager stays running (start via minijail detached)
setsid minijail0 --config /usr/share/minijail/mojo_service_manager.conf -- /usr/bin/mojo_service_manager >/dev/null 2>&1 < /dev/null &
sleep 2
ls -la /run/mojo/

# Start ui via native job with CHROME_COMMAND_FLAG set to valid value? Simply set CHROME_COMMAND_FLAG=/opt/google/chrome/chrome in ui.override
cat > /etc/init/ui.override <<'EOF'
env CHROME_COMMAND_FLAG=/opt/google/chrome/chrome
EOF
initctl reload-configuration 2>/dev/null || true
initctl stop ui-desktop2 2>/dev/null || true
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
initctl status elish-ts-bridge
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 8
UL=$(ls -t /var/log/ui/ui.* | head -n 1)
grep -E "screen_manager|touch_device_manager|Test-modeset|Modeset" "$UL" | tail -n 15
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
