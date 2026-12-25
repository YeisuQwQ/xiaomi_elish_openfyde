import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Non-blocking: configure wpa_supplicant directly via wpa_cli (socket) so wlan0 associates & gets IP even if shill doesn't, and OOBE's online check (NetworkChangeNotifier via NetworkConfigListener/shill) sees WiFi connected!
# Also check shill property ChangedProperties to see if shill noticed wpasupplicant's wlan0. Use timeout 3 for every call and append `</dev/null` so stdin never hangs!
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
timeout 3 iw dev wlan0 link </dev/null 2>&1 | head -n 5
timeout 3 wpa_cli -i wlan0 status </dev/null 2>&1 | head -n 10
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
'''
_, so, _ = c.exec_command(cmd, timeout=10)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
