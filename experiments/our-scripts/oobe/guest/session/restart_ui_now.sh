export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 1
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
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF
initctl start ui
sleep 12
echo "=== SCREEN MANAGER ==="
grep -E "screen_manager|Test-modeset|Modeset|Failed to" /var/log/ui/ui.LATEST | head -n 25
echo "=== PROCESSES ==="
ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 15
