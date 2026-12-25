export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== shill WiFi devices & services ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Devices 2>&1 | head -n 30
echo "=== WifiTethering / Enabled technologies ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.GetAll string:org.chromium.flimflam.Manager 2>&1 | head -n 45

echo "=== trigger RequestScan on wifi device if exists ==="
DEVPATH=$(dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Devices 2>/dev/null | grep "object path" | grep -i wifi | head -n 1 | sed 's/.*"\(.*\)".*/\1/')
echo "WiFi device path: $DEVPATH"
if [ -n "$DEVPATH" ]; then
  dbus-send --system --print-reply --dest=org.chromium.flimflam "$DEVPATH" org.chromium.flimflam.Device.Scan 2>&1 || true
  sleep 5
  dbus-send --system --print-reply --dest=org.chromium.flimflam "$DEVPATH" org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Device string:Type 2>&1 | head -n 10
fi

echo "=== Services count in shill ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Services 2>/dev/null | grep -c "object path"
