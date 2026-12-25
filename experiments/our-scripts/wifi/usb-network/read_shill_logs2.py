import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
grep -iE "shill" /var/log/fydeos.log 2>/dev/null | grep -iE "wifi|wlan0|scan|supplicant|registered|AP list" | tail -n 30
echo "=== current Chrome process and remote debugging port ==="
ps -eo pid,args | grep "chrome" | grep -v "type=" | grep -v grep | head -n 2
netstat -tlnp 2>/dev/null | grep 922 || ss -tlnp 2>/dev/null | grep 922
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
