import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=5, banner_timeout=5, auth_timeout=5, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/vgpt.log 2>/dev/null; echo "---"; ps -eo stat,comm,args | grep -E "vgpt|sda" | grep -v grep; echo "---dmesg tail---"; dmesg | grep -vi "atomic" | tail -n 20', timeout=8)
print(so.read().decode('utf-8', 'replace'))
c.close()
