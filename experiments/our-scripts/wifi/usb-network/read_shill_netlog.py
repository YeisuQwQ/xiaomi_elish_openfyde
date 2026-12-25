import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; grep -iE "wlan0|wifi|wireless|wpasupplicant|supplicant|DeviceInfo|Technology" /var/log/net.log | tail -n 50', timeout=10)
print(so.read().decode('utf-8', 'replace'))
c.close()
