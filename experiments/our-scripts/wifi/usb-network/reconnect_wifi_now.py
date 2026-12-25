import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== saved shill profiles ==="
find /var/lib/shill /mnt/stateful_partition -name "*.profile" -o -name "*shill*" 2>/dev/null | head -n 20
cat /var/lib/shill/profiles/default.profile 2>/dev/null | head -n 40
ls -la /var/lib/shill/ 2>/dev/null

# Ensure wlan0 MAC is valid and wpasupplicant running; start standalone wpa_cli on a separate ctrl socket? Better use existing /run/wpa_supplicant/wlan0 if shill's supplicant is running:
ls -la /run/wpa_supplicant/ 2>/dev/null
'''
_, so, _ = c.exec_command(cmd, timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
