import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ufs-modules'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(mdir + '\\' + name, '/tmp/' + name)
sftp.close()

cmd = (
    'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; '
    'insmod /tmp/ufshcd-core.ko 2>&1; '
    'insmod /tmp/ufshcd-pltfrm.ko 2>&1; '
    'insmod /tmp/ufs-qcom.ko 2>&1; '
    'sleep 5; '
    'cat /proc/partitions; '
    'dmesg | grep -iE "ufs|scsi|sd[a-z]" | tail -n 25'
)
_, so, se = c.exec_command(cmd, timeout=30)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:500])
c.close()
