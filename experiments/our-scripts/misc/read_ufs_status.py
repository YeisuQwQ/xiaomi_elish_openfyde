import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, banner_timeout=8, auth_timeout=8, look_for_keys=False, allow_agent=False)

cmd = 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -la /sys/class/block/; cat /proc/partitions; dmesg | grep -vi "atomic" | tail -n 25 > /tmp/ufs_dmesg.txt; cat /tmp/ufs_dmesg.txt'
_, so, se = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
print('ERR:', se.read().decode('utf-8', 'replace')[:300])
c.close()
