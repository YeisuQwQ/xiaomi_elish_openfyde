export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== search ui.LATEST for touch/input manager logs ==="
grep -iE "touch_device_manager|input_device|device_manager|evdev|ozone/input|TouchDevice|Display::|GetTouch" /var/log/ui/ui.LATEST | head -n 40

echo "=== chrome binary strings for touch device association / ozone touch flags ==="
grep -a -o -E -- "--[a-z0-9-]*(touch|input|evdev)[a-z0-9-]*" /opt/google/chrome/chrome 2>/dev/null | sort -u | head -n 40
