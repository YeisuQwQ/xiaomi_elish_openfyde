import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure cryptohomed uses clean simple script without post-start gdbus block or conflict
cat > /etc/init/cryptohomed.conf <<'EOF'
description "cryptohome"
start on manual-cryptohome
stop on stopping pre-shutdown
respawn
script
  exec /usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 >> /tmp/cryptohomed_stderr.log 2>&1
end script
EOF

# Clean leftover mounts & stale lock files before starting cryptohomed
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 cryptohomed 2>/dev/null || true
sleep 1
for p in /home/chronos/u-* /home/user/* /home/root/* /run/cryptohome/ephemeral_mount/*/user /run/cryptohome/ephemeral_mount/*/root /run/cryptohome/ephemeral_mount/* /home/chronos/user /home/chronos/root; do
  grep -q " $p " /proc/mounts && umount -l "$p" 2>/dev/null || true
done
rm -rf /run/cryptohome/ephemeral_mount/*
rm -f /var/lib/chronos/.oobe_completed

# Ensure mnt_chrome namespace reference is still bound (bind to existing process namespace inode)
if ! mount | grep -q "mnt_chrome"; then
  P1NS=$(readlink /proc/1/ns/mnt)
  TARGET_PID=""
  for p in $(ls /proc | grep -E '^[0-9]+$'); do
    ns=$(readlink /proc/$p/ns/mnt 2>/dev/null)
    if [ -n "$ns" ] && [ "$ns" != "$P1NS" ]; then TARGET_PID=$p; break; fi
  done
  [ -z "$TARGET_PID" ] && TARGET_PID=1
  rm -f /run/namespaces/mnt_chrome; touch /run/namespaces/mnt_chrome
  mount --bind /proc/$TARGET_PID/ns/mnt /run/namespaces/mnt_chrome 2>/dev/null || true
fi
mount | grep mnt_chrome

# Start cryptohomed first and verify it's running
initctl reload-configuration
initctl start cryptohomed
sleep 4
initctl status cryptohomed

# Start powerd before ui (not stop it until ui is running!)
initctl start powerd 2>/dev/null || true
sleep 2

pkill -9 frecon 2>/dev/null || true
initctl start ui
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
initctl status cryptohomed
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep "oobe" | head -n 1
'''
_, so, _ = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'))
c.close()
