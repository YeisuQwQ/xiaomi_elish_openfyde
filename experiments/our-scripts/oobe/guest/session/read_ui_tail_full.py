import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -lt /var/log/ui/ | head -n 10
tail -n 40 /var/log/ui/ui.LATEST
echo "=== all log files modified recently ==="
find /var/log /run -name "*.log" -mmin -10 2>/dev/null | head -n 15
'''
_, so, _ = c.exec_command(cmd, timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
