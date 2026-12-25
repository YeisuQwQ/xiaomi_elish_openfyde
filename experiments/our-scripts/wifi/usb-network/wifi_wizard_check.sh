export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== ath11k messages after fw load ==="
dmesg | grep -iE "ath11k|wlan0|ieee80211|regulatory" | tail -n 25

echo "=== why wlan0 is down: ip link set up test (temporarily test link up/down restore or query iw) ==="
ip link show wlan0 2>/dev/null
which iw wpa_cli 2>/dev/null
wpa_cli -i wlan0 status 2>&1 | head -n 20

echo "=== chrome args for guest session / skip OOBE ==="
grep -a -o -E "force-[a-z0-9-]{3,40}|enable-[a-z0-9-]*guest[a-z0-9-]*|--[a-z0-9-]*guest[a-z0-9-]*" /opt/google/chrome/chrome | sort -u | head -n 40

echo "=== check oobe wizard screen state via CDP later; search cros_config for oobe/guest ==="
grep -r -i "oobe\|guest" /etc/chrome_dev.conf /etc/cros* 2>/dev/null | head -n 20
