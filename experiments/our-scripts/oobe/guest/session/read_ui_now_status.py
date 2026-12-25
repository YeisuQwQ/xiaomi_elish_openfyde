import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
mount | grep -E "sda36|phys|/home|/mnt"
echo "=== procs ==="
ps -eo pid,comm | grep -E "session_manager|chrome|powerd|cryptohomed|mojo"
echo "=== dri owner ==="
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
echo "=== ui.LATEST tail ==="
tail -n 8 /var/log/ui/ui.LATEST 2>/dev/null
echo "=== cdp ==="
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
