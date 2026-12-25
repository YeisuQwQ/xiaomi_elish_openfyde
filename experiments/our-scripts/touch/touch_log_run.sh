export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
cat > /etc/chrome_dev.conf <<'EOF'
!--use-gl
!--use-angle
!--disable-gpu-compositing
--use-gl=angle
--use-angle=gl-egl
--ignore-gpu-blocklist
--no-sandbox
--disable-gpu-sandbox
--disable-seccomp-filter-sandbox
--use-first-display-as-internal
--touch-events=enabled
--enable-touchscreen-mapping
--vmodule=event_source_ozone_evdev*=3,event_device_evdev*=3,touch_device_manager=3,input_device_manager*=3,input_dispatcher=2
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF
initctl start ui
sleep 6
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
echo "=== initial input device discovery lines ==="
grep -iE "evdev|input|touch|device" /var/log/ui/ui.LATEST | grep -viE "Method call|string |interface:|signature:|member:|Attestation|media/capture|device_event_log|ime|keyboard" | head -n 50
