export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /var/log/shill* /var/log/net.log 2>/dev/null
tail -n 50 /var/log/shill.log 2>/dev/null || find /var/log -name "*shill*" -exec tail -n 40 {} \;
echo "=== flimflam introspect ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -n 30
