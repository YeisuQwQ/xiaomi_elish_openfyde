import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(cmd, t=20):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Stop test shill instances and test wpa instances
pkill -9 shill 2>/dev/null || true
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 1

# Create missing state directories with correct ownership!
mkdir -p /var/lib/shill /var/lib/wpa_supplicant /run/wpa_supplicant /var/lib/dbus
chown shill:shill /var/lib/shill 2>/dev/null || chmod 755 /var/lib/shill
chown -R wpa:wpa /var/lib/wpa_supplicant /run/wpa_supplicant 2>/dev/null || chmod 777 /run/wpa_supplicant

# Ensure wlan0 MAC is valid
ip link set wlan0 down 2>/dev/null || true
ip link set dev wlan0 address 02:11:22:33:44:55
ip link set wlan0 up
echo "wlan0 MAC: $(cat /sys/class/net/wlan0/address)"

# Start wpa_supplicant as user 'wpa' using minijail (exact original command from wpasupplicant.conf, without seccomp binary to avoid filter issues or use setpriv)
minijail0 -u wpa -g wpa -G -n -c 3000 -i -- /usr/sbin/wpa_supplicant -u -s -O/run/wpa_supplicant >/tmp/wpa_sys.log 2>&1 &
# minijail0 -i detaches child, so don't background the wrapper; run with nohup setsid and log
sleep 4
echo "=== wpa_supplicant status ==="
ps -eo pid,user,args | grep wpa_supplicant | grep -v grep
cat /tmp/wpa_sys.log | head -n 15
ls -la /run/wpa_supplicant/

# Start shill as user shill with its native wrapper (it uses minijail0 -u shill -g shill -G ... CAPs)
mkdir -p /var/log
nohup sh /usr/share/cros/init/shill.sh >/tmp/shill_sys.log 2>&1 </dev/null &
sleep 6
echo "=== shill status ==="
ps -eo pid,user,args | grep shill | grep -v grep
cat /tmp/shill_sys.log | head -n 15

echo "=== WiFi scan results in net.log ==="
grep -E "WiFi AP list|UpdateFromEndpoints|Device wlan0 registered|presence" /var/log/net.log 2>/dev/null | tail -n 12
ip -4 addr show usb0 | grep inet
'''
o, e = run(cmd, t=30)
print(o)
if e:
    print('STDERR:', e[:300])
c.close()
