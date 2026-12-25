import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

_, so, _ = c.exec_command('cat /proc/partitions | head -n 40; ls -la /dev/sd* /dev/nvme* /dev/mmcblk* 2>/dev/null | head -n 30', timeout=10)
print(so.read().decode('utf-8', 'replace'))
c.close()
