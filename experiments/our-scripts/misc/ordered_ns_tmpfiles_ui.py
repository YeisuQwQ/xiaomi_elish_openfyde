import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Step 1: Unmount nsfs on mnt_chrome so tmpfiles can operate normally
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -rf /run/namespaces/mnt_chrome
mkdir -p /run/namespaces

# Step 2: Run tmpfiles cleanly (now succeeds without EPERM!)
systemd-tmpfiles --create /usr/lib/tmpfiles.d/chromeos.conf 2>&1 || true
ls -la /run/namespaces/ /run/session_manager/

# Step 3: Now bind namespace inode onto the tmpfiles-created file (no tmpfiles running afterwards!)
P1NS=$(readlink /proc/1/ns/mnt)
TP=""
for p in $(ls /proc | grep -E '^[0-9]+$'); do
  ns=$(readlink /proc/$p/ns/mnt 2>/dev/null)
  if [ -n "$ns" ] && [ "$ns" != "$P1NS" ]; then TP=$p; break; fi
done
[ -z "$TP" ] && TP=1
mount --bind /proc/$TP/ns/mnt /run/namespaces/mnt_chrome 2>&1 || true
mount | grep mnt_chrome

# Step 4: ui-pre-start already exits 0, and our ui.conf has tmpfiles? REMOVE tmpfiles stanza from ui.conf so it doesn't fail again!
sed -i '/^tmpfiles /d' /etc/init/ui.conf

# Ensure deps alive (do NOT kill powerd/cryptohomed/dbus)
initctl status powerd | grep -q running || initctl start powerd
initctl status cryptohomed | grep -q running || initctl start cryptohomed
pgrep -x dbus-daemon >/dev/null || initctl start dbus
pgrep -f "mojo_service_manager" >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
sleep 2

pkill -9 frecon 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
initctl reload-configuration
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
ps -eo pid,stat,comm | grep -E "session_manager|chrome" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'))
c.close()
