import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Mount /dev/sda36 read-write and inspect modules for ath11k
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control
mkdir -p /mnt/linux_root
mount /dev/sda36 /mnt/linux_root
echo "mount rc=$?"
ls -d /mnt/linux_root/lib/modules/*
find /mnt/linux_root/lib/modules/7.3.0-elish-arm64+ -name "*ath11k*" 2>/dev/null
ls -la /mnt/linux_root/lib/modules/7.3.0-elish-arm64+/modules.dep 2>&1
# Check usr/lib/modules vs lib/modules symlink
ls -ld /mnt/linux_root/lib /mnt/linux_root/lib/modules /mnt/linux_root/usr/lib/modules 2>&1
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
