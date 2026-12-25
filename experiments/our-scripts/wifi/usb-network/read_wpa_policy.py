import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; find / -name "*wpa_supplicant*conf" 2>/dev/null | head -n 10; cat /usr/share/dbus-1/system.d/*wpa* /etc/dbus-1/system.d/*wpa* 2>/dev/null | head -n 35', timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
