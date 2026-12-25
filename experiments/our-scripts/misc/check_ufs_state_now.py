import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /proc/modules | grep ufs; ls /sys/class/block/ | grep sd; ls -la /tmp/ufs*.ko /tmp/ufshcd* 2>/dev/null; ls -la /mnt/phys/sbin/init 2>/dev/null', timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
