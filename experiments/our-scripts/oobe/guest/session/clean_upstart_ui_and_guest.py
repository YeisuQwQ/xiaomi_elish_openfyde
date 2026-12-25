import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== sm_clean2.log ==="
cat /var/log/ui/sm_clean2.log
echo "=== master41 tail ==="
tail -n 10 /var/log/master41.log 2>/dev/null

# Stop ALL interfering watchdog/stateful jobs cleanly
for j in elish-master41 elish-chrome-debug elish-stateful-lab-watch elish-stateful-lab ui-respawn; do
  initctl stop $j 2>/dev/null || true
done
killall -9 chrome session_manager frecon 2>/dev/null || true
sleep 1

# Keep our 2.2GB /home/.shadow and 3.2GB /mnt/stateful_partition intact!
df -h /home/.shadow /mnt/stateful_partition

# Unmount any mnt_chrome bind and remove file so tmpfiles creates it cleanly
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
mkdir -p /run/namespaces

# Run tmpfiles explicitly for chromeos.conf (now mnt_chrome is not mounted so it succeeds!)
systemd-tmpfiles --create /usr/lib/tmpfiles.d/chromeos.conf 2>&1 || true
ls -la /run/namespaces /run/session_manager

# Restore ui.conf with tmpfiles stanza + clean session_manager exec (NO -i on minijail0 so cryptohomed in outer namespace can enter Chrome's mount namespace!)
cat > /etc/init/ui.conf <<'EOF'
description "User Interface"
start on manual-start-ui-clean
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

tmpfiles /usr/lib/tmpfiles.d/chromeos.conf

pre-start exec /usr/share/cros/init/ui-pre-start

exec minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

# Also write minimal always-exit-0 ui-pre-start (ensure mnt_chrome not pre-mounted so tmpfiles and session_manager both happy)
cat > /usr/share/cros/init/ui-pre-start <<'EOF'
#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /var/log/ui /var/log/chrome /var/spool/support /run/session_manager /sys/fs/cgroup/cpu/ui /sys/fs/cgroup/freezer/ui /sys/fs/cgroup/freezer/ui/chrome_renderers
chown chronos /sys/fs/cgroup/cpu/ui /sys/fs/cgroup/freezer/ui 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
exit 0
EOF
chmod 755 /usr/share/cros/init/ui-pre-start

# Touch bridge restart right before Chrome so ElisTouchScreen udev rule applied BEFORE Chrome opens input
initctl stop elish-ts-bridge 2>/dev/null || true
sleep 1
initctl start elish-ts-bridge 2>/dev/null || true
sleep 2
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger --action=change /sys/class/input/event* 2>/dev/null || true
sleep 1

initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
ps -eo pid,args | grep session_manager | grep -v grep
mount | grep mnt_chrome
ls -la /run/session_manager
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=45)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
