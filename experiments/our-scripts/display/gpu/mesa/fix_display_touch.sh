export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== current backlight ==="
cat /sys/class/backlight/ktz8866-backlight/brightness
cat /sys/class/backlight/ktz8866-backlight/max_brightness
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
cat /sys/class/backlight/ktz8866-backlight/brightness

echo "=== input device props via udevadm ==="
for e in /dev/input/event2 /dev/input/event3; do
  chmod 666 "$e" 2>/dev/null || true
  udevadm info -a -n "$e" 2>/dev/null | grep -E "NAME=|ID_INPUT|DEVNAME" | head -n 10
done

echo "=== check powerd jobs that may dim screen ==="
initctl list | grep -iE "power|light|ambient|dim"
