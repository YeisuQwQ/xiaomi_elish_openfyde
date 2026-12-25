import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Stop any stale ui via Upstart cleanly
initctl stop ui 2>/dev/null || true
killall -9 session_manager chrome 2>/dev/null || true
sleep 1

# Ensure mnt_chrome is NOT mounted (plain file)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
mkdir -p /run/namespaces /run/session_manager
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Write clean ui.conf: NO -i, NO tmpfiles, NO pre/post scripts, NO empty CHROME_COMMAND_FLAG
cat > /etc/init/ui.conf <<'EOF'
description "User Interface"
start on manual-start-clean-ui
stop on starting pre-shutdown
respawn
respawn limit 5 15
oom score -100
kill timeout 10

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui
env LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"

exec minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

# Ensure powerd, cryptohomed, dbus, mojo running
initctl status powerd | grep -q running || initctl start powerd
initctl status cryptohomed | grep -q running || initctl start cryptohomed
pgrep -x dbus-daemon >/dev/null || initctl start dbus
ls /run/mojo/service_manager.sock >/dev/null 2>&1 || (setsid /usr/bin/mojo_service_manager >/tmp/mojo_clean.log 2>&1 </dev/null &)
sleep 2

# Ensure touch bridge & udev rules
pgrep -x elish-ts-bridge >/dev/null || (setsid /usr/sbin/elish-ts-bridge >/tmp/ts_c.log 2>&1 </dev/null &)
sleep 2
udevadm control --reload-rules 2>/dev/null || true

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

initctl status ui
ps -eo pid,args | grep session_manager | grep -v grep
echo "=== mnt_chrome after clean session_manager startup ==="
mount | grep mnt_chrome
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
