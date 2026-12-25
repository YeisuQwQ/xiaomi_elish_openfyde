import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== wlan0 ip addr ==="
ip addr show wlan0
echo "=== iw station status ==="
iw dev wlan0 link 2>&1 || true
echo "=== shill IPConfig info ==="
for s in $(seq 0 130); do
  out=$(timeout 1 dbus-send --system --print-reply --dest=org.chromium.flimflam "/service/$s" org.chromium.flimflam.Service.GetProperties 2>/dev/null)
  if echo "$out" | grep -q "State" && echo "$out" | grep -q "online\|portal\|configuration"; then
    echo "--- service $s ---"
    echo "$out" | grep -E 'string "|"State"|"IPConfig"|"Name"|"Type"|"Gateway"' | head -n 20
  fi
done | head -n 40
echo "=== ping internet via wlan0 ==="
timeout 5 ping -I wlan0 -c 2 223.5.5.5 2>&1 | tail -n 5
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'))
c.close()
