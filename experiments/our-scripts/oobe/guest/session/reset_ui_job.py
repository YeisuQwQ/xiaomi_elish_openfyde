import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=35):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== check /usr/lib64/gbm/dri_gbm.so and libs ==="
ls -la /usr/lib64/gbm/ /usr/lib64/libgbm* /usr/lib64/libgallium-25* 2>&1
echo "=== ui.conf top and respawn ==="
grep -E "start on|stop on|respawn|pre-start|exec " /etc/init/ui.conf

# Clean up stuck jobs and reload configuration to reset respawn counters
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1

# Remove overrides so native ui.conf runs clean
rm -f /etc/init/ui.override /etc/init/ui-desktop.conf /etc/init/ui-desktop2.conf
initctl reload-configuration 2>/dev/null || true
initctl reload-configuration 2>/dev/null || true

# Ensure dbus, cryptohomed, powerd running, mojo running
mkdir -p /var/lib/dbus /run/dbus /run/mojo
if ! pgrep dbus-daemon >/dev/null 2>&1; then
  rm -f /run/dbus.pid
  dbus-uuidgen --ensure
  dbus-daemon --system --fork
  sleep 2
fi
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
pgrep -x mojo_service_manager >/dev/null 2>&1 || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
sleep 3

# Ensure chromeos config private mount exists (session_manager reads /run/chromeos-config!)
ls -la /run/chromeos-config/ 2>&1

pkill -9 frecon 2>/dev/null || true
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 12
initctl status ui
ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 6
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "allocated by" | head -n 3
'''
o, e = run(cmd, t=45)
print(o)
if e:
    print('STDERR:', e[:300])
c.close()
