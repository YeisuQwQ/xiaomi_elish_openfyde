export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Clean chrome_dev.conf (no test flags that cause skips, keep graphics + touch + remote debug)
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
--enable-oobe-test-api
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF

pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1 || true
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
initctl status elish-ts-bridge
initctl status cryptohomed
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 8
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
