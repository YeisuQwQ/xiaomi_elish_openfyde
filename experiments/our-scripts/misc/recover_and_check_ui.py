import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, banner_timeout=6, auth_timeout=6, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Disable system sleep via kernel sysfs so CPU NEVER suspends again!
# Writing 'disk' invalid or 'freeze'? Block via /sys/power/state permissions or keep a persistent wake lock if powerd uses wake locks:
ls /sys/power/wake_lock 2>/dev/null && echo "elish_usb_keepalive" > /sys/power/wake_lock 2>/dev/null || true
# Set powerd prefs to disable idle suspend:
mkdir -p /var/lib/power_manager
echo "true" > /var/lib/power_manager/disable_idle_suspend 2>/dev/null || true
# Also disable via powerd D-Bus if running: SetBacklightsDisabled, DisableIdleSuspend? PowerManager interface has 'DisableIdleSuspend' or SetSuspendsAllowed? Use systemd-inhibit if available, or block /dev/mem_sleep access via chmod 000 on /sys/power/state? /sys/power/state is root-writable only, powerd opens it. Make /sys/power/state immutable? Can't on sysfs.
# ChromeOS powerd checks pref file /var/lib/power_manager/disable_idle_suspend (boolean true = DISABLE idle suspend)! Restart powerd so it reads pref:
if [ -f /var/lib/power_manager/disable_idle_suspend ]; then
  pkill -9 powerd 2>/dev/null || true
  sleep 1
  setsid /usr/bin/powerd >/tmp/pd.log 2>&1 </dev/null &
  sleep 2
fi
echo "wake_lock: $(cat /sys/power/wake_lock 2>/dev/null)"
echo "powerd procs: $(pgrep -x powerd | wc -l)"
ps -eo pid,comm | grep -E "session_manager|chrome" | head -n 6
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
