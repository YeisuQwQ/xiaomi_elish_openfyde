export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Assign valid MAC and bring link up
ip link set dev wlan0 address 02:11:22:33:44:55 2>&1 || true
ip link set wlan0 up 2>&1 || true
sleep 1
ip link show wlan0

# Check wpasupplicant.conf to run cleanly
cat /etc/init/wpasupplicant.conf | grep -A 15 "exec"
# Start wpasupplicant on wlan0 (default wpasupplicant.conf usually runs wpa_supplicant -u -c/etc/wpa_supplicant/wpa_supplicant.conf -p/var/run/wpa_supplicant)
mkdir -p /var/run/wpa_supplicant
cat /etc/wpa_supplicant/wpa_supplicant.conf 2>/dev/null | head -n 15

# Start via upstart or direct
initctl start wpasupplicant 2>&1 || true
sleep 3
initctl status wpasupplicant
ps -eo pid,args | grep wpa_supplicant | grep -v grep

# Check wpa_cli scan works
wpa_cli -i wlan0 status 2>&1 | head -n 10
wpa_cli -i wlan0 scan 2>&1 | head -n 3
sleep 3
wpa_cli -i wlan0 scan_results 2>&1 | head -n 15

# Ask shill to scan wifi via D-Bus (flimflam Manager ScanDevices / EnableTechnology wifi)
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.EnableTechnology string:wifi 2>&1 || true
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.ScanDevices 2>&1 || true
sleep 5

# Query shill Manager properties (Devices, Services)
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Devices 2>&1 | head -n 20
