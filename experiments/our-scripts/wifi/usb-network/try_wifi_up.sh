export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== bring up wlan0 link ==="
ip link set wlan0 up 2>&1 || true
sleep 2
iw dev wlan0 info 2>&1 || true
echo "=== scan nearby wifi networks ==="
timeout 8 iw dev wlan0 scan 2>&1 | grep -E "SSID:|freq:|signal:" | head -n 30
echo "=== check regdomain ==="
iw reg get 2>&1 | head -n 10
