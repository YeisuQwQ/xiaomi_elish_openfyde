export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== IRQ before ==="
grep -i -E "nvt|touch|221|ts" /proc/interrupts 2>/dev/null || cat /proc/interrupts | head -n 25
echo "=== udev properties of event2 ==="
udevadm info --query=property --name=/dev/input/event2 2>&1 | head -n 30
echo "=== udev rules mentioning touch or tablet-mode ==="
ls -la /etc/udev/rules.d/ /usr/lib/udev/rules.d/ 2>/dev/null | grep -iE "touch|tablet|input" | head -n 20
cat /etc/udev/rules.d/75-elish-ignore-tablet-mode.rules 2>/dev/null
echo "=== starting 12s touch monitor on event2 NOW (touch screen please!) ==="
/tmp/touch_diag /dev/input/event2
