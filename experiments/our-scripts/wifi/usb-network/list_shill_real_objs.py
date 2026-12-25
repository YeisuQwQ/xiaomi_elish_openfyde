import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
grep -a -o -E "/[a-zA-Z0-9_/-]{3,50}" /usr/bin/shill | sort -u | grep -v "^/usr\\|^/lib\\|^/etc\\|^/proc\\|^/var\\|^/tmp\\|^/org/chromium/[A-Z]" | head -n 50
echo "=== find actual D-Bus paths via D-Bus monitor or introspection on known shill prefixes ==="
for p in /org/chromium/flimflam/manager /flimflam/manager /org/chromium/NetworkManager /shill/manager /org/freedesktop/NetworkManager; do
  timeout 2 dbus-send --system --print-reply --dest=org.chromium.flimflam "$p" org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -c 250; echo " [$p]"
done
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
