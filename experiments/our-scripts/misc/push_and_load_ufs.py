import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ufs-modules'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(mdir + '\\' + name, '/tmp/' + name)
sftp.close()

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /proc/version
for m in ufshcd-core ufshcd-pltfrm ufs-qcom; do
  echo "=== insmod $m ==="
  insmod /tmp/$m.ko 2>&1 || echo "insmod failed rc=$?"
done
sleep 6
echo "=== /proc/partitions ==="
cat /proc/partitions
echo "=== dmesg tail (ufs/scsi/usb) ==="
dmesg | tail -n 40
'''
_, so, se = c.exec_command(cmd, timeout=30)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:500])
c.close()
