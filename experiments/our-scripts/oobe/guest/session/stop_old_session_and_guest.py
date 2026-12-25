import paramiko
import subprocess
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== active sessions in session_manager ==="
dbus-send --system --print-reply --dest=org.chromium.SessionManager /org/chromium/SessionManager org.chromium.SessionManagerInterface.RetrieveActiveSessions 2>&1 | head -n 10

# Call Unmount via cryptohomed D-Bus (org.chromium.UserDataAuth / org.chromium.CryptohomeInterface Unmount / CleanUpStaleNonownedDaemonStores) or unmount manually after stopping ui
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2

# Cleanly unmount ALL existing cryptohome mounts (under /home/chronos, /home/user, /home/root, /run/cryptohome/ephemeral_mount)
# Use losetup / umount -l from deepest paths first
for p in /home/chronos/u-* /home/user/* /home/root/* /run/cryptohome/ephemeral_mount/*/user /run/cryptohome/ephemeral_mount/*/root /run/cryptohome/ephemeral_mount/* /home/chronos/user /home/chronos/root; do
  if mountpoint -q "$p" 2>/dev/null || grep -q " $p " /proc/mounts; then
    umount -l "$p" 2>/dev/null || true
  fi
done
# Also detach loop devices for ephemeral_mount
losetup -D 2>/dev/null || true
mount | grep -E "cryptohome|ephemeral|/home/" || echo "ALL USER MOUNTS CLEANLY UNMOUNTED!"

# Restart cryptohomed fresh so its internal session table resets to 0 active sessions!
initctl stop cryptohomed 2>/dev/null || true
pkill -9 cryptohomed 2>/dev/null || true
sleep 2
rm -rf /run/cryptohome/ephemeral_mount/*
initctl start cryptohomed 2>&1
sleep 5
initctl status cryptohomed

# Start ui cleanly via native job
pkill -9 frecon 2>/dev/null || true
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 14
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=45)
print(so.read().decode('utf-8', 'replace'))
c.close()
