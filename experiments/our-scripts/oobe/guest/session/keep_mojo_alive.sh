export PATH=/usr/bin:/bin:/usr/sbin:/sbin
pkill -9 mojo_service_manager 2>/dev/null || true
rm -f /run/mojo/service_manager.sock
# Run directly without minijail (we saw direct run worked fine earlier and accepted connections!)
setsid /usr/bin/mojo_service_manager > /tmp/mojo_run.log 2>&1 < /dev/null &
sleep 3
echo "=== mojo process alive? ==="
ps -eo pid,args | grep mojo_service | grep -v grep
cat /tmp/mojo_run.log | head -n 10
ls -la /run/mojo/

# Now restart Chrome/ui cleanly without killing powerd until after
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 2

# Check powerd and cryptohomed running
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
sleep 2

rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 6
UL=$(ls -t /var/log/ui/ui.* | head -n 1)
grep -E "Test-modeset|Modeset|Matched|Failed" "$UL" | tail -n 10
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
