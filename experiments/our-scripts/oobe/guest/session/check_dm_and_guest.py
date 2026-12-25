import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /etc/init/device_managementd.conf 2>/dev/null | head -n 35
initctl status device_managementd
ps -eo pid,args | grep device_management | grep -v grep
# If device_managementd failed due to TPM/TLS cert missing, run it directly via minijail config:
if ! dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.DeviceManagement 2>/dev/null | grep -q true; then
  echo "Starting device_managementd directly..."
  ls -la /usr/share/minijail/device_managementd.conf
  setsid minijail0 --config /usr/share/minijail/device_managementd.conf -- /usr/sbin/device_managementd >/tmp/dmd.log 2>&1 </dev/null &
  sleep 4
  cat /tmp/dmd.log 2>/dev/null | tail -n 10
fi
dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.DeviceManagement 2>&1 | tail -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
