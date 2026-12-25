export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== shill visible services via dbus-send ==="
dbus-send --system --print-reply --dest=org.chromium.shill.Manager /org/chromium/shill.Manager org.chromium.shill.Manager.GetServices 2>&1 | head -n 40
echo "=== shill properties ==="
dbus-send --system --print-reply --dest=org.chromium.shill.Manager /org/chromium/shill.Manager org.freedesktop.DBus.Properties.GetAll string:org.chromium.shill.Manager 2>&1 | head -n 50
