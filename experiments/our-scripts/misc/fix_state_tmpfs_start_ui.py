import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Clean up the tiny failed loop mount and unmount android overmounts if any
umount -l /mnt/stateful_partition/unencrypted/android/root_rw 2>/dev/null || true
umount -l /mnt/stateful_partition/unencrypted/android/vendor_rw 2>/dev/null || true
umount -l /mnt/stateful_partition/unencrypted/android/root 2>/dev/null || true
umount -l /mnt/stateful_partition/unencrypted/android/vendor 2>/dev/null || true
umount -l /opt/google/containers/android/rootfs/root 2>/dev/null || true
umount -l /opt/google/containers/android/vendor 2>/dev/null || true

# Unmount loop from stateful and mount 2GB tmpfs directly (reports 2GB capacity, uses almost zero RAM!)
umount -l /mnt/stateful_partition 2>/dev/null || true
mount -t tmpfs -o size=2000M tmpfs /mnt/stateful_partition
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
chown -R chronos:chronos /mnt/stateful_partition 2>/dev/null || true
chmod 0755 /mnt/stateful_partition /mnt/stateful_partition/var /mnt/stateful_partition/home
echo "stateful tmpfs mounted:" $(df -h /mnt/stateful_partition | tail -n 1)

# Also mount a 2GB tmpfs over /home/.shadow so cryptohome vault loop files have plenty of space without touching rootfs 331MB!
umount -l /home/.shadow 2>/dev/null || true
mount -t tmpfs -o size=2000M tmpfs /home/.shadow
chmod 0711 /home/.shadow
echo "shadow tmpfs mounted:" $(df -h /home/.shadow | tail -n 1)

# Bind /var onto /mnt/stateful_partition/var so /var space also reports big free space (bind mount on top of existing mounts? unmount any submounts of /var? No, bind mount /mnt/stateful_partition/var over /var, keep /var/log working)
# Check if /var has important logs; bind only if /var free < 1GB:
if [ $(df -m /var | awk 'NR==2{print $4}') -lt 1000 ]; then
  mount --bind /mnt/stateful_partition/var /var
  mkdir -p /var/log/ui /var/log/chrome /var/lib/dbus /var/lib/shill
fi

# Now run chromeos_startup briefly to regenerate /run/chromeos-config with the large stateful and shadow mounts active:
timeout 10 chromeos_startup --verbosity=1 --encrypted_stateful >/tmp/cs_tmpfs.log 2>&1 || true
df -h /mnt/stateful_partition /home/.shadow

# Clean mnt_chrome: keep ns-holder's existing nsfs or plain? Keep existing ns-holder mnt_chrome (proven working nsfs); check current mount:
mount | grep mnt_chrome

# Ensure powerd, cryptohomed, mojo, touch bridge running cleanly (single instances):
initctl status powerd | grep -q running || initctl start powerd 2>/dev/null || true
initctl status cryptohomed | grep -q running || initctl start cryptohomed 2>/dev/null || true
ls /run/mojo/service_manager.sock >/dev/null 2>&1 || (mkdir -p /run/mojo; setsid /usr/bin/mojo_service_manager >/tmp/mojo_ok.log 2>&1 </dev/null &)
pgrep -x elish-ts-bridge >/dev/null || (setsid /usr/sbin/elish-ts-bridge >/tmp/ts_ok.log 2>&1 </dev/null &)
sleep 3

# Start ui using clean ui.conf (remove pre-start/tmpfiles blockers by giving clean ui.conf matching v40's known working minijail -i exec)
cat > /etc/init/ui.conf <<'EOF'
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
env LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"

exec minijail0 -i --no-default-runtime-environment \
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== FINAL CHECK ==="
initctl status ui
ps -eo comm | grep -E "session_manager|chrome" | sort | uniq -c
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
df -h /mnt/stateful_partition /home/.shadow
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=55)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
