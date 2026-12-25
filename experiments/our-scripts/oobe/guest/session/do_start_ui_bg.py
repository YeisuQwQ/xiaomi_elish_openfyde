import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Upload a small script and launch via setsid with complete redirection so SSH closes immediately
sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >/tmp/do_ui.log 2>&1
echo "start ui begin"
# Kill stale processes safely via python /proc/self/cmdline exact argv0 match (not shell args!)
python3 /dev/stdin <<'PYEOF'
import os, signal
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    p = int(pid)
    if p in (1, os.getpid(), os.getppid()): continue
    try:
        cmd = open(f'/proc/{p}/cmdline', 'rb').read().split(b'\x00')[0].decode(errors='replace')
    except Exception:
        continue
    if os.path.basename(cmd) in ('chrome', 'session_manager', 'frecon'):
        try: os.kill(p, 9)
        except Exception: pass
PYEOF

pkill -9 frecon 2>/dev/null || true
# Ensure powerd running
if ! pgrep -x powerd >/dev/null; then
  /usr/bin/powerd >/tmp/pd2.log 2>&1 &
  sleep 3
fi

# Mount physical linux partition & bind user data dirs
mkdir -p /mnt/phys
mount /dev/sda36 /mnt/phys 2>/dev/null || true
mkdir -p /mnt/phys/home/.shadow /mnt/phys/home/chronos /mnt/phys/home/user /mnt/phys/home/root
mount --bind /mnt/phys/home/.shadow /home/.shadow 2>/dev/null || true
mount --bind /mnt/phys/home/chronos /home/chronos 2>/dev/null || true
mount --bind /mnt/phys/home/user /home/user 2>/dev/null || true
mount --bind /mnt/phys/home/root /home/root 2>/dev/null || true
chown -R chronos:chronos /home/chronos 2>/dev/null || true

# Run chromeos_startup to ensure /run/chromeos-config exists
ls /run/chromeos-config/v1 >/dev/null 2>&1 || timeout 5 chromeos_startup --verbosity=1 --encrypted_stateful >/run/cs_q.log 2>&1 || true

umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Start touch bridge via its Upstart job (with udev rules!)
initctl start elish-ts-bridge 2>/dev/null || (setsid /usr/sbin/elish-ts-bridge >/tmp/ts.log 2>&1 </dev/null &)
sleep 2
udevadm control --reload-rules 2>/dev/null || true
udevadm trigger --action=change /sys/class/input/event* 2>/dev/null || true

initctl reload-configuration 2>/dev/null || true
initctl start ui >>/tmp/do_ui.log 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
echo "DONE_START_UI"
'''
sftp = c.open_sftp()
with sftp.file('/tmp/do_ui_clean.sh', 'w') as f:
    f.write(sh)
sftp.chmod('/tmp/do_ui_clean.sh', 0o755)
sftp.close()

_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; setsid /tmp/do_ui_clean.sh >/dev/null 2>&1 </dev/null < /dev/null &', timeout=5)
ch_so.channel.close()
c.close()

time.sleep(25)

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /tmp/do_ui.log
echo "=== procs ==="
ps -eo pid,comm | grep -E "session_manager|chrome" | head -n 8
echo "=== dri ==="
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
echo "=== cdp ==="
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so2, _ = c2.exec_command(cmd, timeout=15)
print(so2.read().decode('utf-8', 'replace'))
c2.close()
