import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Check if previous python script is still hanging on initctl stop - kill it, then run ui cleanly
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Kill old hanging initctl stop processes (only initctl processes, safe)
python3 /dev/stdin <<'PYEOF'
import os, signal
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    p = int(pid)
    if p in (1, os.getpid(), os.getppid()): continue
    try:
        cmd = open(f'/proc/{p}/cmdline', 'rb').read().decode(errors='replace').split('\x00')
    except Exception:
        continue
    if cmd and os.path.basename(cmd[0]) == 'initctl':
        try: os.kill(p, 9)
        except Exception: pass
PYEOF

# Ensure powerd stays alive (session_manager crashes if powerd absent)
if ! ps -eo comm | grep -q powerd; then
  setsid /usr/bin/powerd >/tmp/powerd_d.log 2>&1 </dev/null &
  sleep 3
fi

# Bind physical storage dirs on outer root so data persists on UFS
mkdir -p /mnt/phys
mount /dev/sda36 /mnt/phys 2>/dev/null || true
echo "sda36 mounted on mnt/phys: $(mount | grep -c '/mnt/phys ')"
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

# Ensure chromeos-config dir is generated
ls /run/chromeos-config/v1/ 2>/dev/null || (timeout 5 chromeos_startup --verbosity=1 --encrypted_stateful >/run/cs_quick.log 2>&1 || true)

# Ensure mnt_chrome is plain file
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Touch bridge running?
if ! ps -eo comm | grep -q elish-ts-bridge; then
  setsid /usr/sbin/elish-ts-bridge >/tmp/tsb.log 2>&1 </dev/null &
fi
sleep 2

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
# Start ui via Upstart (redirect all stdout/stderr to file so daemon fds don't hang SSH)
initctl start ui >/tmp/initctl_ui.log 2>&1 </dev/null &
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
cat /tmp/initctl_ui.log 2>/dev/null
ps -eo pid,comm | grep -E "session_manager|chrome" | head -n 6
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'))
c.close()
