import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
for p in $(pgrep -f /tmp/vgpt.py); do
  echo "PID=$p stack:"
  cat /proc/$p/stack 2>/dev/null || cat /proc/$p/wchan
  echo ""
done
ls -la /dev/sda*
cat /sys/class/block/sda/dev
ls -la /sys/bus/platform/devices/1d84000.ufshc/ 2>&1 | head -n 15
cat /sys/bus/platform/devices/1d84000.ufshc/power/runtime_status 2>&1
dmesg | grep -iE "ufshcd|ufs-|err|error|fail|timeout|abort" | grep -vi "hdr: no" | tail -n 25
'''
_, so, _ = c.exec_command(cmd, timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
