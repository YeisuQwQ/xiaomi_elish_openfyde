import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=40):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Run original chromeos_startup (without --encrypted_stateful so it mounts normal stateful on our existing partition, or same flag as original ui used)
TERM=xterm timeout 30 chromeos_startup --verbosity=1 --encrypted_stateful > /run/chromeos_startup.log 2>&1 || true
tail -n 5 /run/chromeos_startup.log

# Also ensure dbus & mojo & cryptohomed & powerd running AFTER chromeos_startup (since chromeos_startup kills some)
pgrep dbus-daemon >/dev/null || (rm -f /run/dbus.pid; dbus-daemon --system --fork)
pgrep -x mojo_service_manager >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
sleep 2

pkill -9 frecon 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 12
initctl status ui
ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 8
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "allocated by|fb=" | head -n 6
'''
print(run(cmd, t=55))
c.close()
