export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Tag event6 as touchscreen (not touchpad) with size matching screen in mm too
echo 'SUBSYSTEM=="input", KERNEL=="event6", ENV{ID_INPUT_TOUCHSCREEN}="1", ENV{ID_INPUT_TOUCHPAD}="", ENV{ID_INPUT_TABLET}="1", ENV{ID_INPUT_WIDTH_MM}="151", ENV{ID_INPUT_HEIGHT_MM}="243"' > /etc/udev/rules.d/99-elish-bridge-ts.rules
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger --action=change /sys/class/input/event6 2>/dev/null || true
sleep 1
udevadm info --query=property --name=/dev/input/event6

initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
initctl start ui
sleep 10
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
grep -E "touch_device_manager" /var/log/ui/ui.LATEST | grep -E "Received device|Matched" | head -n 10
