import paramiko
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -la /var/log/ui/; tail -n 20 /var/log/ui/ui.LATEST 2>/dev/null; ls -la /run/chromeos-config/v1/ 2>&1', timeout=10)
print(so.read().decode('utf-8', 'replace'))
c.close()
