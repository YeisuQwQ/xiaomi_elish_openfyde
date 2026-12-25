export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== all touch device manager lines in current chrome log ==="
grep -h "touch_device_manager" /var/log/ui/ui.2025* | grep -E "Matched|Received device|Unmatched" | tail -n 10
echo "=== touch bridge status ==="
initctl status elish-ts-bridge
ps -eo pid,args | grep -E "elish-ts-bridge|mojo_service_manager" | grep -v grep
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
