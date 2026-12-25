export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure wpasupplicant stays running
initctl start wpasupplicant 2>/dev/null || true
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Restart shill cleanly via upstart so it reloads devices & connects to dbus
initctl stop shill 2>/dev/null || true
pkill -9 shill 2>/dev/null || true
sleep 1
# Remove shill pre-start state wipe or keep original (it preserves /var/lib/shill profiles)
initctl start shill 2>&1
sleep 6
initctl status shill
initctl status wpasupplicant

# Query Manager via its actual D-Bus path (/org/chromium/flimflam/Manager? Let's check chrome strings or introspect root node children)
dbus-send --system --print-reply --dest=org.chromium.flimflam /org/chromium/flimflam org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -n 10
for path in / /org/chromium/flimflam /manager; do
  out=$(dbus-send --system --print-reply --dest=org.chromium.flimflam "$path" org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Technologies 2>&1)
  if echo "$out" | grep -q "wifi"; then
    echo "FOUND Manager path: $path"
    echo "$out"
    dbus-send --system --print-reply --dest=org.chromium.flimflam "$path" org.freedesktop.DBus.Properties.GetAll string:org.chromium.flimflam.Manager 2>&1 | head -n 40
    break
  fi
done

# Also check wpa_supplicant D-Bus interface directly for scan results!
echo "=== wpa_supplicant fi.w1.wpa_supplicant1 Interfaces ==="
dbus-send --system --print-reply --dest=fi.w1.wpa_supplicant1 /fi/w1/wpa_supplicant1 org.freedesktop.DBus.Properties.Get string:fi.w1.wpa_supplicant1 string:Interfaces 2>&1 | head -n 20
