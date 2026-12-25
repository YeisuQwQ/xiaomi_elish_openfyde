import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Run tmpfiles for chromeos.conf explicitly
systemd-tmpfiles --create /usr/lib/tmpfiles.d/chromeos.conf 2>&1 || true
systemd-tmpfiles --create --remove /usr/lib/tmpfiles.d/cros-ui.conf 2>/dev/null || true
ls -la /run/session_manager/ /run/chrome/ 2>&1

# Restore ui.conf without manual-start override: use original clean exec without empty CHROME_COMMAND_FLAG and without post-start script block
cat > /etc/init/ui.conf <<'EOF'
description "User Interface"
author "chromium-os-dev@chromium.org"

oom score never
start on manual-start-ui-clean
stop on starting pre-shutdown
respawn
respawn limit 5 15

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui

tmpfiles /usr/lib/tmpfiles.d/chromeos.conf

pre-start exec /usr/share/cros/init/ui-pre-start

exec minijail0 -i --no-default-runtime-environment \
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

pkill -9 sm-lm 2>/dev/null || true
initctl stop sm-lm 2>/dev/null || true
rm -f /etc/init/sm-lm.conf
initctl reload-configuration
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1

# Ensure deps alive
initctl status powerd | grep -q running || initctl start powerd
initctl status cryptohomed | grep -q running || initctl start cryptohomed
pgrep -x dbus-daemon >/dev/null || initctl start dbus
pgrep -f "mojo_service_manager" >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
sleep 2
pkill -9 frecon 2>/dev/null || true

initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
ps -eo pid,stat,comm | grep -E "session_manager|chrome" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'))
c.close()
