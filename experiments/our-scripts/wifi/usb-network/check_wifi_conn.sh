export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ip addr show
echo "=== routes ==="
ip route show
echo "=== shill & wpa status ==="
initctl status shill
initctl status wpasupplicant
echo "=== wifi networks via wpa_supplicant dbus ==="
dbus-send --system --print-reply --dest=fi.w1.wpa_supplicant1 /fi/w1/wpa_supplicant1 org.freedesktop.DBus.Properties.Get string:fi.w1.wpa_supplicant1 string:Interfaces 2>&1 | head -n 10
