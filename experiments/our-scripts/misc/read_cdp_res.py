import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/cdp_res.log 2>&1; echo ===MOUNT; mount | grep chronos | head -n 5; echo ===DRI; cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1', timeout=10)
print(so.read().decode('utf-8', 'replace'))
c.close()
