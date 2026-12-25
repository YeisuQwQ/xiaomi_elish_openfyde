import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== listening ports ==="
ss -tlnp 2>/dev/null || cat /proc/net/tcp | head -n 20

# Find shill's exported D-Bus object root paths by checking /proc/net/unix or calling List on root of org.chromium.flimflam? Try common ChromeOS shill root path:
# ChromeOS shill Manager path is /org/chromium/flimflam (or /), service name is org.chromium.flimflam
for mp in / /org/chromium/flimflam /org/chromium/flimflam/manager /manager; do
  out=$(dbus-send --system --print-reply --dest=org.chromium.flimflam "$mp" org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:AvailableTechnologies 2>&1)
  echo "MP=$mp out=$out" | head -c 300; echo ""
done

# Also list all D-Bus nodes exported by shill's bus connection name by checking bus driver? Simple: use lshal/busctl or introspect /org
dbus-send --system --print-reply --dest=org.chromium.flimflam /org org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -n 5
# Use GetManagedObjects on all shill owned paths found by listing /proc? Let's check org.chromium.flimflam in dbus config policy:
cat /etc/dbus-1/system.d/org.chromium.flimflam.conf 2>/dev/null | head -n 20
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
