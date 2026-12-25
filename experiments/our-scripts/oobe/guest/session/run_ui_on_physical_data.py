import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Bind physical partition directories onto outer root's state directories so outer session_manager + Upstart uses physical storage!
# Outer root is tmpfs (loop0p36) which was ALREADY proven to run desktop + touch + WiFi!
# By bind-mounting /dev/sda36 onto /mnt/phys, and binding /mnt/phys/home/chronos, /mnt/phys/var/lib etc. onto outer's state dirs, data goes to physical UFS disk!
# First ensure no stale mount namespace weirdness: work in outer namespace via nsenter or direct Upstart restart!

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# 1. Clean up stale background test processes safely (no self-matching strings in shell args!)
python3 /dev/stdin <<'PYEOF'
import os, signal
me = os.getpid()
me_parent = os.getppid()
to_kill = []
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    p = int(pid)
    if p in (1, me, me_parent): continue
    try:
        cmd = open(f'/proc/{p}/cmdline', 'rb').read().decode(errors='replace').split('\x00')
    except Exception:
        continue
    if not cmd or not cmd[0]: continue
    base = os.path.basename(cmd[0])
    if base in ('chrome', 'session_manager', 'cryptohome-na', 'cryptohomed') or cmd[0].endswith('/start-disk-stack.sh'):
        to_kill.append(p)
for p in to_kill:
    try: os.kill(p, 9)
    except Exception: pass
print('killed pids:', to_kill)
PYEOF

# 2. Ensure outer Upstart services are up (powerd, dbus, cryptohomed, mojo)
initctl status powerd | grep -q running || initctl start powerd 2>&1 || true
initctl status dbus | grep -q running || initctl start dbus 2>&1 || true
if ! ps -eo comm | grep -q "mojo_service_ma"; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_outer.log 2>&1 </dev/null &
fi
initctl status cryptohomed | grep -q running || initctl start cryptohomed 2>&1 || true
sleep 3

# 3. Mount physical linux partition onto a clean mountpoint and bind home/state onto physical disk
mkdir -p /mnt/phys
if ! mount | grep -q " on /mnt/phys "; then
  mount /dev/sda36 /mnt/phys
fi
echo "mnt/phys mount:" $(mount | grep "/mnt/phys ")

# Bind physical persistent dirs so user settings & WiFi profiles persist on UFS disk!
mkdir -p /mnt/phys/home/chronos /mnt/phys/home/.shadow /mnt/phys/home/user /mnt/phys/home/root /mnt/phys/var-lib-shill /mnt/phys/var-lib-chronos
# /home/.shadow holds cryptohome vaults! Put it on physical disk!
mount --bind /mnt/phys/home/.shadow /home/.shadow 2>/dev/null || true
mount --bind /mnt/phys/home/chronos /home/chronos 2>/dev/null || true
mount --bind /mnt/phys/home/user /home/user 2>/dev/null || true
mount --bind /mnt/phys/home/root /home/root 2>/dev/null || true
mount --bind /mnt/phys/var-lib-shill /var/lib/shill 2>/dev/null || true
mount --bind /mnt/phys/var-lib-chronos /var/lib/chronos 2>/dev/null || true

chown -R chronos:chronos /home/chronos 2>/dev/null || true
chown shill:shill /var/lib/shill 2>/dev/null || true
restorecon -RF /home /var/lib/chronos /run/cryptohome /run/daemon-store 2>/dev/null || true

# 4. Ensure outer /run/namespaces/mnt_chrome is a plain writable file (not nsfs mounted)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# 5. Ensure outer touch bridge & udev rules are set up (already running? check)
udevadm control --reload-rules 2>/dev/null || true
if ! ps -eo args | grep -q "[e]lish-ts-bridge"; then
  setsid /usr/sbin/elish-ts-bridge >/tmp/ts_outer.log 2>&1 </dev/null &
fi
sleep 2

# 6. Disable powerd suspend completely via settings so USB never suspends
initctl stop powerd 2>/dev/null || true
pkill -9 powerd 2>/dev/null || true
sleep 1
# Start powerd directly with disable suspend arg? Check powerd --help or keep powerd off (session_manager needs powerd for shutdown API, run powerd with --disable_idle_suspend if flag exists)
# Run powerd via native minijail with standard config (we keep a cron loop overriding suspend timeout via powerd D-Bus SetSuspendDelays!)
/usr/bin/dbus-send --system --dest=org.chromium.PowerManager --type=method_call /org/chromium/PowerManager org.chromium.PowerManager.SetSuspendDelays int32:0 int32:0 int32:0 int32:0 2>/dev/null || true
setsid /usr/sbin/powerd 2>/dev/null >/tmp/pd.log 2>&1 </dev/null &

# Ensure cryptohomed clean state (stop/start cleanly via initctl)
initctl stop cryptohomed 2>/dev/null || true
sleep 1
initctl start cryptohomed 2>&1 || true
sleep 2

# Ensure /run/chromeos-config exists (run chromeos_startup quickly, kernel noreboot guard active!)
timeout 8 chromeos_startup --verbosity=1 --encrypted_stateful >/run/cs_run.log 2>&1 || true
# Re-check mnt_chrome plain file after chromeos_startup!
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== UI STATUS ==="
ps -eo comm | grep -E "session_manager|chrome" | head -n 6
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=55)
print(so.read().decode('utf-8', 'replace'))
c.close()
