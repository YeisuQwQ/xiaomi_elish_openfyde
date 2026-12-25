import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "ui status: $(initctl status ui)"
ps -eo pid,stat,comm | grep -E "session_manager|chrome" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3
ls -lt /var/log/ui/ | head -n 4
for f in $(ls -t /var/log/ui/ui.* | head -n 3); do
  if [ $(stat -c%s $f) -gt 5000 ]; then
    echo "Log: $f"
    grep -iE "touch_device_manager|Matched|Unmatched" $f | head -n 12
    break
  fi
done
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
