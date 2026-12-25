import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Stop interfering master jobs and make sure no watchdog script kills ui
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
for j in elish-master41 elish-chrome-debug elish-pre-desktop elish-ramos-master; do
  initctl stop $j 2>/dev/null || true
done
pkill -9 -f "elish-master41.sh" 2>/dev/null || true

# Clean stale session_manager/chrome
python3 /dev/stdin <<'PYEOF'
import os, signal
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    p = int(pid)
    if p in (1, os.getpid(), os.getppid()): continue
    try:
        cmd0 = open(f'/proc/{p}/cmdline', 'rb').read().split(b'\\x00')[0].decode(errors='replace')
    except Exception:
        continue
    if os.path.basename(cmd0) in ('chrome', 'session_manager', 'frecon', 'clobber-state'):
        try: os.kill(p, 9)
        except Exception: pass
PYEOF

# Ensure mnt_chrome is plain writable file, physical sda36 mounted and bound for user data
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

mkdir -p /mnt/phys
mount /dev/sda36 /mnt/phys 2>/dev/null || true
echo "sda36 mounted on /mnt/phys: $(mount | grep -c 'sda36 on /mnt/phys')"

# Bind persistent dirs on physical disk to outer paths so cryptohome vaults & profiles go to real UFS disk
mkdir -p /mnt/phys/home/.shadow /mnt/phys/home/chronos /mnt/phys/home/user /mnt/phys/home/root /mnt/phys/var-lib-shill /mnt/phys/var-lib-chronos
mount --bind /mnt/phys/home/.shadow /home/.shadow 2>/dev/null || true
mount --bind /mnt/phys/home/chronos /home/chronos 2>/dev/null || true
mount --bind /mnt/phys/home/user /home/user 2>/dev/null || true
mount --bind /mnt/phys/home/root /home/root 2>/dev/null || true
mount --bind /mnt/phys/var-lib-shill /var/lib/shill 2>/dev/null || true
mount --bind /mnt/phys/var-lib-chronos /var/lib/chronos 2>/dev/null || true
chown -R chronos:chronos /home/chronos 2>/dev/null || true
chown shill:shill /var/lib/shill 2>/dev/null || true
restorecon -RF /home /var/lib/chronos /run/cryptohome /run/daemon-store 2>/dev/null || true

# Ensure mnt_chrome is plain file AFTER mounts
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

# Ensure chromeos-config generated
ls /run/chromeos-config/v1 >/dev/null 2>&1 || timeout 5 chromeos_startup --verbosity=1 --encrypted_stateful >/tmp/cs_again.log 2>&1 || true
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

# Ensure powerd & cryptohomed & mojo & dbus running
initctl status powerd | grep -q running || initctl start powerd
initctl status dbus | grep -q running || initctl start dbus
initctl status cryptohomed | grep -q running || initctl start cryptohomed
if ! pgrep -x mojo_service_ma >/dev/null; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_run.log 2>&1 </dev/null &
fi
sleep 2

# Touch bridge: stop and start via initctl (clean single instance)
initctl stop elish-ts-bridge 2>/dev/null || true
sleep 1
initctl start elish-ts-bridge 2>/dev/null || true
sleep 2
udevadm control --reload-rules 2>/dev/null || true

# Start ui via clean ui.conf (write clean ui.conf without tmpfiles & without interfering scripts)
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

exec minijail0 -i --no-default-runtime-environment \\
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \\
  /sbin/session_manager \\
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

initctl reload-configuration 2>/dev/null || true
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== RESULT ==="
ps -eo pid,comm | grep -E "session_manager|chrome" | head -n 6
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
# Run with all fds detached and read status after fixed delay via separate exec
_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /bin/sh -c ' + repr(cmd) + ' >/tmp/run_ui_clean.log 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

time.sleep(40)

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
_, so, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/run_ui_clean.log; echo ===LATEST; tail -n 8 /var/log/ui/ui.LATEST 2>/dev/null', timeout=15)
print(so.read().decode('utf-8', 'replace'))
c2.close()
