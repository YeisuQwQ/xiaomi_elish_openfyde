export PATH=/usr/bin:/bin:/usr/sbin:/sbin
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E 'title|url' | head -n 6
