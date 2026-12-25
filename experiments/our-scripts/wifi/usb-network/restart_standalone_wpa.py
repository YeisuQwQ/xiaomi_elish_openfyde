import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=25):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Stop hung D-Bus wpa_supplicant
initctl stop wpasupplicant 2>/dev/null || true
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 1

# Write clean wpa_supplicant.conf with ctrl_interface
cat > /tmp/wpa_direct.conf <<'EOF'
ctrl_interface=/run/wpa_direct
ctrl_interface_group=0
ap_scan=1
country=CN
EOF
mkdir -p /run/wpa_direct

# Start standalone wpa_supplicant directly (no -u D-Bus mode, uses nl80211)
ip link set dev wlan0 address 02:11:22:33:44:55
ip link set wlan0 up
setsid /usr/sbin/wpa_supplicant -B -D nl80211 -i wlan0 -c /tmp/wpa_direct.conf -O /run/wpa_direct > /tmp/wpa_direct.log 2>&1 </dev/null &
sleep 3

W="wpa_cli -p /run/wpa_direct -i wlan0"
$W status | head -n 10
echo "=== triggering scan ==="
$W scan
sleep 5
echo "=== scan results ==="
$W scan_results | head -n 30
echo "=== log ==="
tail -n 15 /tmp/wpa_direct.log
'''
o, e = run(cmd, t=35)
print(o)
if e:
    print('STDERR:', e[:300])
c.close()
