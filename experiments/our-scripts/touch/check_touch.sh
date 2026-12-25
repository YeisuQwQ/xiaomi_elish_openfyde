export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl stop powerd 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== which chrome process has /dev/input/event* open? ==="
for p in /proc/[0-9]*; do
  comm=$(cat $p/comm 2>/dev/null)
  hits=$(ls -l $p/fd 2>/dev/null | grep "input/event")
  if [ -n "$hits" ]; then
    echo "PID ${p#/proc/} ($comm):"
    echo "$hits"
  fi
done

echo "=== evdev / touch / input errors in ui.LATEST and chrome logs ==="
grep -iE "evdev|touch|input|udev|libinput|event2" /var/log/ui/ui.LATEST /var/log/chrome/chrome 2>/dev/null | grep -vE "Method call|signature:|interface:|member:|string |language_defaults" | head -n 40

echo "=== current DRM plane rotation and src/dst rect ==="
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "plane\[46\]|src-pos|rotation=" -A 2 | head -n 25
