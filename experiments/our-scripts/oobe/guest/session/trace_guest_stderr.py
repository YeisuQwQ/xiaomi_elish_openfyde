import paramiko, time, json, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# 1. Stop elish-master41 interference via kill of specific PID 921 (and elish-chrome-debug), clean restart cryptohomed with stderr -> /tmp/chd_stderr2.log
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
kill -9 921 2>/dev/null || true
# Kill elish-chrome-debug children
for p in $(pgrep -f chrome-debug 2>/dev/null); do [ "$p" != "$$" ] && kill -9 $p 2>/dev/null || true; done

# Ensure mnt_chrome is NOT bound to random nsfs; clean it so session_manager can create its OWN namespace via brillo::MountNamespace!
# Notice: session_manager C1(FilePath) MountNamespace::Create() REQUIRES /run/namespaces/mnt_chrome to be a plain mountpoint-able file (tmpfiles creates it), AND session_manager unshares its own mount namespace at startup!
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome
mkdir -p /run/session_manager /run/cryptohome/ephemeral_mount /run/daemon-store /run/daemon-store-cache /home/.shadow /home/user /home/root

# Kill and restart cryptohomed via Upstart cleanly with stderr redirected to a log file
initctl stop cryptohomed 2>/dev/null || true
pkill -9 cryptohomed 2>/dev/null || true
sleep 1

# Start cryptohomed with stderr logged so we see exact mount error!
setsid /usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 --vmodule=session_manager*=3 > /tmp/chd_stdout.log 2> /tmp/chd_stderr2.log </dev/null &
sleep 3

# Ensure powerd, dbus, mojo all running
pgrep -x powerd >/dev/null || (setsid /usr/bin/powerd >/tmp/pd.log 2>&1 </dev/null &)
pgrep -x dbus-daemon >/dev/null || dbus-daemon --system --fork
ls /run/mojo/service_manager.sock >/dev/null 2>&1 || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)

# Ensure /run/chromeos-config exists (run chromeos_startup briefly)
ls /run/chromeos-config/v1 >/dev/null 2>&1 || timeout 6 chromeos_startup --verbosity=1 --encrypted_stateful >/tmp/cs_x.log 2>&1 || true
# Make sure mnt_chrome is still plain file after chromeos_startup
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

# Kill stale chrome/session_manager and launch session_manager via minijail0 WITHOUT -i (remove -i so mount namespace is SHARED with cryptohomed's mount namespace view -> /run/namespaces/mnt_chrome created by session_manager is VISIBLE to cryptohomed in outer namespace!)
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
sleep 1

echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
LSB_RELEASE="16700.56.23.11" setsid minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >/var/log/ui/sm_noi.log 2>&1 </dev/null &
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
echo "=== dri ==="
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
echo "=== mnt_chrome after session_manager startup ==="
mount | grep mnt_chrome || echo "mnt_chrome not mounted by session_manager"
ls -la /run/namespaces/
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=35)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
