import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== wlan & wifi modules ==="
ls -la /sys/class/net/
cat /proc/modules | grep -E "ath11k|cfg80211|mac80211"
find /lib/modules -name "ath11k*.ko*" 2>/dev/null | head -n 10
# Load ath11k_pci if modules exist or modprobe finds them
modprobe ath11k_pci 2>&1 || true
sleep 3
ls -la /sys/class/net/wlan0 2>&1 || true
for i in 1 2 3 4 5 6 7 8; do
  if [ -d /sys/class/net/wlan0 ]; then
    ip link set wlan0 down 2>/dev/null || true
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true
    break
  fi
  sleep 1
done
echo "MAC=$(cat /sys/class/net/wlan0/address 2>/dev/null)"
initctl status wpasupplicant
initctl status shill
# Check shill devices via dbus
gdbus introspect --system --dest org.chromium.flimflam --object-path / --recurse 2>/dev/null | grep -E "Path '/(device|service)/" | head -n 10
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
