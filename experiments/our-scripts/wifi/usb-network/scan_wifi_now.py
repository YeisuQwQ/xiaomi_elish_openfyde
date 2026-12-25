import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=25):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
W="wpa_cli -p /run/wpa_supplicant -i wlan0"
$W status | head -n 12
$W scan | head -n 3
sleep 4
echo "=== WIFI SCAN RESULTS (SSID / signal) ==="
$W scan_results | head -n 30

echo "=== Check shill device objects ==="
for n in 1 2 3; do
  echo "--- /device/$n ---"
  dbus-send --system --print-reply --dest=org.chromium.flimflam "/org/chromium/flimflam/device/$n" org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -c 200
  echo ""
done
'''
o, e = run(cmd)
print(o)
c.close()
