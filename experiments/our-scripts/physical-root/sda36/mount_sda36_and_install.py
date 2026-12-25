import paramiko, os, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# 1. Upload exact UFS modules (vermagic matches 7.3.0-elish-arm64+ exactly)
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ufs-modules-exact'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(os.path.join(mdir, name), '/tmp/' + name)
sftp.close()

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
insmod /tmp/ufshcd-core.ko 2>&1 || true
insmod /tmp/ufshcd-pltfrm.ko 2>&1 || true
insmod /tmp/ufs-qcom.ko 2>&1 || true
sleep 5
ls -la /dev/sda36 2>&1
# Create device node if missing
python3 - <<'PYEOF'
import os
if not os.path.exists('/sys/class/block/sda36'):
    print('sda36 NOT in sysfs!')
else:
    maj, mnr = map(int, open('/sys/class/block/sda36/dev').read().strip().split(':'))
    if not os.path.exists('/dev/sda36'):
        os.mknod('/dev/sda36', 0o60600, os.makedev(maj, mnr))
    print('sda36 node ready:', maj, mnr)
PYEOF

echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true

# Unmount and clear the accidental directory created on RAM rootfs, then mount real physical partition
umount /mnt/diskroot 2>/dev/null || true
rm -rf /mnt/diskroot
mkdir -p /mnt/diskroot
mount /dev/sda36 /mnt/diskroot
echo "MOUNT_SDA36_RC=$?"
mount | grep /mnt/diskroot
ls -la /mnt/diskroot/sbin/init /mnt/diskroot/usr/lib64/libgbm* /mnt/diskroot/usr/lib64/gbm/ /mnt/diskroot/usr/lib64/libgallium* 2>&1
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'))
c.close()
