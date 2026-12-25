import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Check current cryptohomed and mounts
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ps -eo pid,args | grep -E "cryptohomed|session_manager" | grep -v grep; mount | grep -E "mnt_chrome|chronos|/var |stateful"; df -h', timeout=10)
print('STATE BEFORE:\n' + so.read().decode(), flush=True)

# Bind /var onto 3.3GB stateful/var so cryptohome vaults (/var/lib/... & /home/.shadow?) also see free space!
# In ChromeOS cryptohome vaults live in /home/.shadow (loop image inside /home/.shadow which is on rootfs loop0p36 337MB!).
# CRITICAL: cryptohome vaults are created in /home/.shadow!! Mounting /mnt/stateful_partition wasn't enough because /home/.shadow is on / (337MB free)!
# Mount a 2.5GB ext4 image over /home/.shadow too!
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Create a 2.5GB ext4 image on /tmp (tmpfs) and mount it on /home/.shadow so cryptohome vault creation has 2.5GB free space!
mkdir -p /run/shadowfs
truncate -s 2500M /run/shadowfs/shadow.img
mkfs.ext4 -F -q /run/shadowfs/shadow.img
mount -o loop /run/shadowfs/shadow.img /home/.shadow
chmod 0711 /home/.shadow
mkdir -p /home/.shadow/daemon_store /home/user /home/root

# Also mount 1.5GB ext4 over /mnt/stateful_partition and /var if /var is on small rootfs:
df -h /home/.shadow /mnt/stateful_partition /var /run/daemon-store

# Ensure cryptohomed single instance clean via Upstart
initctl stop cryptohomed 2>/dev/null || true
killall -9 cryptohomed 2>/dev/null || true
sleep 2
# Clean session/caches
rm -rf /run/cryptohome/* 2>/dev/null || true
mkdir -p /run/cryptohome/ephemeral_mount /run/daemon-store /run/daemon-store-cache

umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

# Start cryptohomed via NATIVE Upstart so its D-Bus service name org.chromium.Cryptohome is registered cleanly by single process
initctl start cryptohomed 2>&1 || true
sleep 5
initctl status cryptohomed
ps -eo pid,args | grep cryptohomed | grep -v grep

# Check D-Bus owner of org.chromium.Cryptohome and org.chromium.UserDataAuth
dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.Cryptohome 2>&1 | tail -n 2
dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.UserDataAuth 2>&1 | tail -n 2

# Ensure powerd, mojo, touch running
pgrep -x powerd >/dev/null || (setsid /usr/bin/powerd >/tmp/pd.log 2>&1 </dev/null &)
ls /run/mojo/service_manager.sock >/dev/null 2>&1 || (mkdir -p /run/mojo; setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
pgrep -x elish-ts-bridge >/dev/null || (setsid /usr/sbin/elish-ts-bridge >/tmp/ts.log 2>&1 </dev/null &)

# Start session_manager via minijail0 WITHOUT -i
pkill -9 session_manager chrome 2>/dev/null || true
sleep 1
pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
LSB_RELEASE="16700.56.23.11" setsid minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >/var/log/ui/sm_clean2.log 2>&1 </dev/null &
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
mount | grep mnt_chrome
df -h /home/.shadow
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 2
'''
_, so, _ = c.exec_command(cmd, timeout=50)
print('SETUP RESULT:\n' + so.read().decode('utf-8', 'replace'), flush=True)
c.close()
