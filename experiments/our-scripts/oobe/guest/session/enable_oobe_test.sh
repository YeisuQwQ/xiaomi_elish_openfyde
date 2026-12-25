export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure touch bridge still running!
if ! pgrep -f /tmp/ts_typea >/dev/null 2>&1; then
  chmod 666 /dev/uinput 2>/dev/null || true
  (/tmp/ts_typea >/tmp/ts_typea.log 2>&1 &)
  sleep 1
fi

initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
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
--use-first-display-as-internal
--touch-events=enabled
--enable-oobe-test-api
--oobe-skip-network-setup-for-testing
--oobe-skip-new-user-check-for-testing
--oobe-skip-postlogin
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF
initctl start ui
sleep 10
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
grep -E "touch_device_manager|WizardController" /var/log/ui/ui.LATEST | grep -E "Matched|SetCurrentScreen" | head -n 6
