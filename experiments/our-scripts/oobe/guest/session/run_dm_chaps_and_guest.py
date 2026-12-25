import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Start chapsd and device_managementd via their native Upstart jobs (so D-Bus name policies allow their users!)
initctl list | grep -E "chapsd|device_management|tpm_managerd"
initctl start chapsd 2>&1 || true
initctl start device_management 2>&1 || true
initctl start device-management 2>&1 || true
initctl start tpm_managerd 2>&1 || true
sleep 4
ps -eo pid,args | grep -E "chapsd|device_management|tpm_managerd" | grep -v grep
echo "=== D-Bus names check ==="
dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ListNames 2>&1 | grep -E "chromium" | head -n 20
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
