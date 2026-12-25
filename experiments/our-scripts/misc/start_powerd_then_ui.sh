export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure dbus running
if ! pgrep dbus-daemon >/dev/null 2>&1; then
  rm -f /run/dbus.pid
  dbus-daemon --system --fork
  sleep 2
fi
ps -eo pid,comm | grep dbus-daemon

initctl start powerd 2>&1 || true
sleep 3
initctl status powerd

# Start cryptohomed too
initctl start cryptohomed 2>&1 || true
sleep 3
initctl status cryptohomed

# Now start ui (powerd is running!)
pkill -9 frecon 2>/dev/null || true
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1 || true
sleep 10

# Keep brightness high (set before stopping powerd AFTER ui started)
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
initctl status elish-ts-bridge
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
