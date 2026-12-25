export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mount -o remount,rw / 2>/dev/null || true
initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
sleep 1
rm -f /tmp/all-gbm.log /var/log/ui/ui.LATEST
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
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
LD_PRELOAD=/usr/lib64/liballgbm.so
EOF
initctl start ui
sleep 8
echo "=== last 60 lines of ALL GBM calls ==="
tail -n 60 /tmp/all-gbm.log
