import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== Introspect org.chromium.UserAuthenticationService ==="
timeout 5 dbus-send --system --print-reply --dest=org.chromium.UserAuthenticationService /org/chromium/UserAuthenticationService org.freedesktop.DBus.Introspectable.Introspect 2>&1 | tr '"' '\n' | grep -E "name=|Start|Auth|Session|Prepare|Mount|Vault" | head -n 60

echo "=== Check which PID owns org.chromium.UserAuthenticationService ==="
dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.GetConnectionUnixProcessID string:org.chromium.UserAuthenticationService 2>&1 | tail -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
