export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl stop ui 2>/dev/null || true
initctl stop powerd 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 1
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
rm -rf /home/chronos/* 2>/dev/null || true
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
--ozone-override-screen-size=1600,2560
--touch-events=enabled
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF
initctl start ui
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
grep -E "screen_manager|orientation|rotation|touch|Touch" /var/log/ui/ui.LATEST | grep -vE "Method call|interface:|signature:|member:|string " | head -n 25
