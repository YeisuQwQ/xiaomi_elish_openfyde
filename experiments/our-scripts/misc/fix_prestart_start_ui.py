import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat > /usr/share/cros/init/ui-pre-start <<'EOF'
#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /var/log/ui /var/log/chrome /var/spool/support /run/session_manager /run/chrome /sys/fs/cgroup/cpu/ui /sys/fs/cgroup/freezer/ui /sys/fs/cgroup/freezer/ui/chrome_renderers
ln -sf ui.LATEST /var/log/ui/current 2>/dev/null || true
chown -R chronos /var/spool/support /sys/fs/cgroup/cpu/ui /sys/fs/cgroup/freezer/ui 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
exit 0
EOF
chmod 755 /usr/share/cros/init/ui-pre-start

# Ensure ui.conf start condition allows manual start cleanly (not stuck on stopped cgroups)
python3 - <<'PY'
p = '/etc/init/ui.conf'
t = open(p).read()
import re
t = re.sub(r'^start on .*$', 'start on manual-start-clean-ui', t, flags=re.M)
# Also ensure CHROME_COMMAND_FLAG line is not passing empty arg
t = t.replace('  "${CHROME_COMMAND_FLAG}" \\\n', '')
open(p, 'w').write(t)
PY

initctl reload-configuration
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1

# Ensure powerd, cryptohomed, mojo, dbus all alive
initctl status powerd | grep -q running || initctl start powerd
initctl status cryptohomed | grep -q running || initctl start cryptohomed
pgrep -x dbus-daemon >/dev/null || initctl start dbus
pgrep -f "mojo_service_manager" >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
sleep 2

pkill -9 frecon 2>/dev/null || true
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 14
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
