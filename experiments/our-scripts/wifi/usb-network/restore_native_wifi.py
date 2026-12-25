import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=25):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Kill our standalone test wpa_supplicant
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 1

# Ensure wlan0 MAC is valid & up (shill requires non-zero MAC; shill will enable interface itself)
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Start native wpasupplicant via Upstart (D-Bus mode that shill talks to)
initctl start wpasupplicant 2>&1
sleep 4
initctl status wpasupplicant
ps -eo pid,args | grep wpa_supplicant | grep -v grep

# Make sure shill enables WiFi technology via D-Bus (org.chromium.flimflam.Manager on path /manager? Find Manager path from shill itself or use EnableTechnology)
# Check net.log for Manager D-Bus object path:
grep -i "D-Bus\|dbus\|registered\|WiFi AP" /var/log/net.log | tail -n 15

# Trigger scan via shill D-Bus (Manager is at /manager or /):
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.EnableTechnology string:wifi 2>&1 || true
sleep 6
echo "=== net.log last WiFi entries ==="
grep -iE "wlan0|ScanDone|UpdateFromEndpoints|WiFi AP|presence" /var/log/net.log | tail -n 20
'''
o, e = run(cmd, t=40)
print(o)
if e:
    print('STDERR:', e[:200])
c.close()
