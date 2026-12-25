import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ps -eo pid,user,args | grep -E "shill|wpa_supplicant" | grep -v grep
sleep 3
echo "=== shill wifi registration & scan results in /tmp/shill_fg.log ==="
grep -iE "wifi|wlan0|ScanDone|UpdateFromEndpoints|Manager|dbus" /tmp/shill_fg.log | tail -n 35
ls -la /var/log/net.log 2>/dev/null && grep -E "WiFi AP list|UpdateFromEndpoints" /var/log/net.log | tail -n 15
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
