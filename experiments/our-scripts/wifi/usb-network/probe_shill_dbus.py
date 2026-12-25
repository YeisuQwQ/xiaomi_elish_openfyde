import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Use gdbus (if present) or simple dbus-send to query org.chromium.flimflam Manager at root path '/'
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== root path properties ==="
timeout 3 dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.GetAll string:org.chromium.flimflam.Manager 2>&1 | head -c 600
echo ""
echo "=== shill log via journal or syslog socket ==="
ls -la /var/log/syslog /run/rsyslogd /var/log/net* 2>&1
echo "=== shill network link state ==="
ip link show wlan0
timeout 3 iw dev wlan0 info 2>&1 | head -n 8
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
