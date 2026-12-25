import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /etc/lsb-release 2>/dev/null

# Put LSB_RELEASE and other standard vars into ui.conf env block AND export them
LSB_VAL=$(grep '^CHROMEOS_RELEASE_DESCRIPTION=' /etc/lsb-release | cut -d= -f2-)
LSB_VER=$(grep '^CHROMEOS_RELEASE_VERSION=' /etc/lsb-release | cut -d= -f2-)
[ -z "$LSB_VER" ] && LSB_VER="14541.0.0"
[ -z "$LSB_VAL" ] && LSB_VAL="$LSB_VER"

# Clean ui.conf with all env vars present
cat > /etc/init/ui.conf <<EOF
description "User Interface"
start on manual-start-ui-clean
stop on starting pre-shutdown
respawn
respawn limit 5 15
oom score never

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui
env LSB_RELEASE="$LSB_VAL"
env LSB_RELEASE_TIME="0"
env CHROMEOS_RELEASE_DESCRIPTION="$LSB_VAL"
env CHROMEOS_RELEASE_VERSION="$LSB_VER"
env CHROMEOS_RELEASE_BOARD="arm64-vmware-com"

pre-start exec /usr/share/cros/init/ui-pre-start

exec minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager > "\${UI_LOG_DIR}/\${UI_LOG_FILE}" 2>&1
EOF

# Also make ui-pre-start export LSB vars for session_manager? Upstart env already injects them!
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1

initctl status powerd | grep -q running || initctl start powerd
initctl status cryptohomed | grep -q running || initctl start cryptohomed
pgrep -x dbus-daemon >/dev/null || initctl start dbus
pgrep -f "mojo_service_manager" >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
sleep 2

pkill -9 frecon 2>/dev/null || true
initctl reload-configuration
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 14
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
