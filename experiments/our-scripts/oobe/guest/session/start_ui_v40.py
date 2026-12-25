import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
tail -n 15 /var/log/elish-pre-desktop.log 2>/dev/null
pgrep -x mojo_service_ma >/dev/null && echo "mojo OK" || echo "mojo missing"
pgrep -f "/usr/bin/mojo_service_manager" >/dev/null && echo "mojo path OK" || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
sleep 2
# Ensure chromeos_startup files exist (run quick version with timeout 10 if not present)
ls -la /run/chromeos-config/ 2>&1 | head -n 5
pkill -9 frecon 2>/dev/null || true
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=35)
print(so.read().decode('utf-8', 'replace'))
c.close()
