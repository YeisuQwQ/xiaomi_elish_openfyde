import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /bin/sh /tmp/run_sftp_ui.sh; echo EXIT=$?', timeout=55)
out = so.read().decode('utf-8', 'replace')
err = se.read().decode('utf-8', 'replace')
print('SCRIPT OUT:\n' + out)
if err:
    print('SCRIPT ERR:\n' + err[:1000])
c.close()

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
_, so2, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/sftp_ui.log; echo ===UI; tail -n 6 /var/log/ui/ui.LATEST; echo ===DRI; cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2', timeout=15)
print('STATUS:\n' + so2.read().decode('utf-8', 'replace'))
c2.close()
