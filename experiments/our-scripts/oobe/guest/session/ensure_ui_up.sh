export PATH=/usr/bin:/bin:/usr/sbin:/sbin
for i in 1 2 3; do
  sleep 4
  st=$(initctl status ui 2>&1 | head -n 1)
  echo "state: $st"
  case "$st" in
    *"start/running"*) break ;;
  esac
  if echo "$st" | grep -q "post-stop\|stop/waiting"; then
    pkill -9 session_manager 2>/dev/null || true
    pkill -9 chrome 2>/dev/null || true
    sleep 1
    initctl start ui 2>/dev/null || true
  fi
done
sleep 8
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
