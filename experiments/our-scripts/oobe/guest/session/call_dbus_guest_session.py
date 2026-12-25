import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Run dbus-send (native C binary, does NOT hang in futex like python!) to introspect UserDataAuth interfaces and call guest mount directly!
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
killall -9 python3 python3.11 2>/dev/null || true
echo "=== introspect UserDataAuth /org/chromium/UserDataAuth ==="
timeout 5 dbus-send --system --print-reply --dest=org.chromium.UserDataAuth /org/chromium/UserDataAuth org.freedesktop.DBus.Introspectable.Introspect 2>&1 | grep -E 'method name=|arg name=' | head -n 60

echo "=== introspect Cryptohome legacy /org/chromium/Cryptohome ==="
timeout 5 dbus-send --system --print-reply --dest=org.chromium.Cryptohome /org/chromium/Cryptohome org.freedesktop.DBus.Introspectable.Introspect 2>&1 | grep -E 'method name=' | head -n 40

echo "=== check cryptohomed running & how many ==="
pgrep -a cryptohomed
echo "=== check mount namespace file ==="
mount | grep mnt_chrome
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
