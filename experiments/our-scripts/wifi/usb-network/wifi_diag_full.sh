export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== 1. network services status ==="
initctl status dbus
initctl status shill
initctl status wpasupplicant
initctl status patchpanel
ps -eo pid,args | grep -iE "shill|wpa_supplicant|patchpanel" | grep -v grep

echo "=== 2. wlan0 link & MAC ==="
ip link show wlan0
iw dev wlan0 info 2>&1

echo "=== 3. shill.conf pre-start script ==="
sed -n '/pre-start/,/^end script/p' /etc/init/shill.conf | head -n 40

echo "=== 4. dbus system bus names ==="
dbus-send --system --print-reply --dest=org.freedesktop.DBus / org.freedesktop.DBus.ListNames 2>&1 | head -n 45
