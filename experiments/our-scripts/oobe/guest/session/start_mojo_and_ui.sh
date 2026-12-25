export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl list | grep -iE "mojo|service-manager"
cat /etc/init/mojo-service-manager.conf 2>/dev/null || cat /etc/init/mojo_service_manager.conf 2>/dev/null | head -n 40

# Start mojo service manager
for j in mojo-service-manager mojo_service_manager cros-mojo-service-manager; do
  initctl start $j 2>&1 || true
done
sleep 3
ls -la /run/mojo/ /var/run/mojo/ 2>/dev/null
initctl list | grep -i mojo

# Also start cryptohomed and shill if needed
initctl start cryptohomed 2>&1 || true
initctl start shill 2>&1 || true
sleep 3

# Cleanly start ui (kill frecon first!)
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 2
pkill -9 frecon 2>/dev/null || true

# Use our clean exec without CHROME_COMMAND_FLAG empty arg & without ui-pre-start blocking
cat > /etc/init/ui-desktop2.conf <<'EOF'
description "Desktop session manager"
oom score never
start on manual-start-desktop
respawn
respawn limit 3 10
exec minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager
EOF
initctl reload-configuration 2>/dev/null || true
initctl start ui-desktop2 > /var/log/ui/d2.log 2>&1 &
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui-desktop2
initctl status elish-ts-bridge
ps -eo pid,stat,comm | grep -E 'chrome|session_' | head -n 12
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 10
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 6
