import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
for sub in device service; do
  echo "=== children of /$sub ==="
  dbus-send --system --print-reply --dest=org.chromium.flimflam "/$sub" org.freedesktop.DBus.Introspectable.Introspect 2>&1 | grep 'node name' | head -n 30
done

echo "=== find Manager path via /profile or checking dbus.conf policy ==="
grep -r "org.chromium.flimflam" /etc/dbus-1/system.d/*.conf 2>/dev/null | grep -i "path\|interface" | head -n 10
# Try Manager methods on root or /manager with correct interface: ChromeOS shill manager interface is org.chromium.flimflam.Manager on path / (or /manager). Why GetAll returned []? Maybe properties names are 'Technologies'?
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.GetProperties 2>&1 | head -c 1000
echo ""
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
