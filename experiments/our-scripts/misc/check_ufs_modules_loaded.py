import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /proc/modules | head -n 30
ls -la /sys/class/ufs/ 2>&1
ls -la /sys/bus/platform/devices/ | grep -i ufs
# Re-run insmod via quick timeout and capture immediate error string
timeout 5 insmod /tmp/ufshcd-core.ko 2>&1; echo "core rc=$?"
timeout 5 insmod /tmp/ufshcd-pltfrm.ko 2>&1; echo "pltfrm rc=$?"
timeout 5 insmod /tmp/ufs-qcom.ko 2>&1; echo "qcom rc=$?"
sleep 3
cat /proc/partitions
dmesg | grep -iE "ufs|ufshc|scsi" | tail -n 30
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'))
c.close()
