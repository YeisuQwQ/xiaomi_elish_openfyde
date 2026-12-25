export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui-desktop2
initctl list | grep -i mojo
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 10
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 6
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
