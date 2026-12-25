import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Restart ONLY wpasupplicant so shill reconnects to it and picks up wlan0 with its non-zero MAC (never touch shill or usb0!)
initctl stop wpasupplicant 2>&1 || true
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 2
ip link set dev wlan0 address 02:11:22:33:44:55
ip link set wlan0 up
initctl start wpasupplicant 2>&1 || true
sleep 6
echo "wlan0 MAC: $(cat /sys/class/net/wlan0/address)"
# Check shill devices via dbus Introspect (find /device entries and their names)
dbus-send --system --print-reply --dest=org.chromium.flimflam /device org.freedesktop.DBus.ObjectManager.GetManagedObjects 2>&1 | grep -iE "wlan0|usb0|Device/|Interface" | head -n 15
# Also check if shill now sees wifi service list count:
ls -la /run/shill* 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
