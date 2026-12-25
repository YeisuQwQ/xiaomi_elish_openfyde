import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\local_cdp_guest.py', '/tmp/local_cdp.py')
sftp.close()

_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; python3 -u /tmp/local_cdp.py', timeout=30)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:800])
c.close()
