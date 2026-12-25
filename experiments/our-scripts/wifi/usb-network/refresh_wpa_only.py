import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "wlan0 MAC now: $(cat /sys/class/net/wlan0/address)"
# Restart ONLY wpasupplicant (never touch shill or dbus -> usb0 stays UP!)
initctl stop wpasupplicant 2>/dev/null || true
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 2
initctl start wpasupplicant 2>&1 || true
sleep 5
initctl status wpasupplicant
initctl status shill
ps -eo pid,comm | grep -E "shill|wpa_supplicant" | head -n 5
# Check wpa_supplicant log in syslog or shill log location
find /var/log -name "*.log" -mmin -10 2>/dev/null | head -n 10
grep -r -l "shill" /var/log/ 2>/dev/null | head -n 5
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c.close()
