import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Verify ext4 label & mount read-only at /mnt/linux_test to verify files!
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
blkid /dev/sda36 2>&1
mkdir -p /mnt/linux_test
mount -o ro /dev/sda36 /mnt/linux_test 2>&1
echo "mount rc=$?"
ls /mnt/linux_test/ 2>&1
ls -la /mnt/linux_test/sbin/init /mnt/linux_test/etc/init/ui.conf /mnt/linux_test/usr/sbin/elish-ts-bridge 2>&1
cat /mnt/linux_test/etc/fstab 2>&1
umount /mnt/linux_test 2>&1
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c.close()
