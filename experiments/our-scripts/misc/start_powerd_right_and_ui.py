import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /usr/bin/powerd
# Start powerd via its native Upstart job (runs pre-start & minijail properly)
initctl start powerd 2>&1
sleep 4
initctl status powerd
pgrep -x powerd && echo "POWERD RUNNING OK"

# Start session_manager directly via minijail0 with --login-manager (clean exec, no empty arg)
mkdir -p /run/session_manager /run/chrome
chmod 755 /run/session_manager
pkill -9 frecon 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true

setsid minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager --login-manager > /var/log/ui/sm-v40.log 2>&1 </dev/null &
sleep 14

echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status powerd
ps -eo pid,stat,comm | grep -E "session_manager|chrome" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=35)
print(so.read().decode('utf-8', 'replace'))
c.close()
