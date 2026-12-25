import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /sys/firmware/devicetree/base/soc@0/ufshc@1d84000/status 2>&1; echo ""
ls -la /sys/bus/platform/drivers/ | grep -i ufs
ls -la /sys/bus/platform/drivers/ufs-qcom/ 2>&1
ls -la /sys/bus/platform/devices/ | grep -i ufs
dmesg | grep -iE "ufshcd|ufs-qcom" | tail -n 20
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
