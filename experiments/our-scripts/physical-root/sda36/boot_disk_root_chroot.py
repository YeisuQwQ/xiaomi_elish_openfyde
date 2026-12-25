import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Check what is currently running in RAM system and mount sda36 cleanly to configure it
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /newroot
if ! mount | grep -q " /newroot "; then
  mount /dev/sda36 /newroot
fi
echo "mount /dev/sda36 status=$?"
ls -la /newroot/usr/lib64/libgbm.so.1.0.0 /newroot/usr/lib64/gbm/dri_gbm.so /newroot/lib/modules/7.3.0-elish-arm64+/ 2>&1 | head -n 15
# Check ath11k firmware present in physical root
find /newroot -name "*ath11k*" -o -name "*QCA6390*" 2>/dev/null | head -n 10
# Check powerd.conf in physical root to disable suspend completely
cat /newroot/etc/init/powerd.conf 2>/dev/null | head -n 30
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
