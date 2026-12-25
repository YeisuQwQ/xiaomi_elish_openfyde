import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=5, banner_timeout=5, auth_timeout=5, look_for_keys=False, allow_agent=False)

# Pure bash builtins: write power/control=on, auto_hibern8=0, disable runtime pm via power/control
cmd = r'''
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null
# Check regulator driver loaded & UFS phy regulators: read uevent of phy
while read -r l; do echo "$l"; done < /sys/bus/platform/devices/1d84000.ufshc/uevent
while read -r l; do echo "rt: $l"; done < /sys/bus/platform/devices/1d84000.ufshc/power/runtime_status
# Try setting sdev (SCSI device) pm: power/control on scsi hosts/targets
for d in /sys/devices/platform/soc@0/1d84000.ufshc/*; do :; done
# List ufs device paths in sysfs via globbing (builtin!)
for p in /sys/class/block/sda/device/power/control; do
  echo on > "$p" 2>/dev/null && echo "set $p ok"
done
while read -r l; do echo "sda pm: $l"; done < /sys/class/block/sda/device/power/runtime_status
'''
_, so, _ = c.exec_command(cmd, timeout=8)
print(so.read().decode('utf-8', 'replace'))
c.close()
