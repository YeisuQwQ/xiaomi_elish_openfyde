export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure touch bridge stays running
if ! pgrep -f /tmp/ts_typea >/dev/null 2>&1; then
  chmod 666 /dev/uinput 2>/dev/null || true
  (/tmp/ts_typea >/tmp/ts_typea.log 2>&1 &)
  sleep 1
fi

# Bring up WiFi with valid MAC so wlan0 is usable
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Create OOBE completed markers in all candidate locations
touch /chronos/.oobe_completed 2>/dev/null || (mkdir -p /chronos && touch /chronos/.oobe_completed)
ln -sf /mnt/stateful_partition /chronos 2>/dev/null || true
touch /mnt/stateful_partition/.oobe_completed 2>/dev/null || true
touch /var/cache/.oobe_completed 2>/dev/null || true

initctl stop ui 2>/dev/null || true
sleep 1
pkill -9 chrome 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
sleep 1
rm -rf /home/chronos/* 2>/dev/null || true
rm -f /var/log/ui/ui.LATEST

# Use ui.override to append --oobe-skip-to-login directly to session_manager exec args? Simpler: chrome_dev.conf flags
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
--oobe-skip-to-login
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF

# Also patch ui.override to add --oobe-skip-to-login to session_manager directly via CHROME_COMMAND_FLAG? session_manager parses its own argv. Let's add env CHROME_DEV_ARGS? session_manager passes /etc/chrome_dev.conf contents as Chrome args (not session_manager args).
# Better: wrap /sbin/session_manager via ui.override exec so session_manager itself receives --oobe-skip-to-login!
cat > /usr/sbin/session_manager_wrap.sh <<'EOF'
#!/bin/sh
exec /sbin/session_manager.real --oobe-skip-to-login "$@"
EOF
chmod 755 /usr/sbin/session_manager_wrap.sh
if [ ! -f /sbin/session_manager.real ]; then
  cp /sbin/session_manager /sbin/session_manager.real
fi
cat > /usr/sbin/session_manager_wrap.sh <<'EOF'
#!/bin/sh
exec /sbin/session_manager.real --oobe-skip-to-login "$@"
EOF
chmod 755 /usr/sbin/session_manager_wrap.sh

# Update ui.conf exec line to use our wrapper? Keep original args, easiest: modify /etc/init/ui.conf exec to call wrapper with same flags
cp /etc/init/ui.conf /etc/init/ui.conf.bak
sed -i 's|  /sbin/session_manager \\|  /usr/sbin/session_manager_wrap.sh \\|' /etc/init/ui.conf 2>/dev/null || true
grep -A 5 "exec minijail0" /etc/init/ui.conf

initctl reload-configuration 2>/dev/null || true
initctl start ui
sleep 10
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
grep -E "WizardController|Current screen|Oobe" /var/log/ui/ui.LATEST | grep -iE "screen|wizard|skip" | head -n 15
curl -s http://127.0.0.1:9229/json | grep '"url"' | head -n 5
