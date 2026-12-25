export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ip link set dev wlan0 address 02:11:22:33:44:55 2>&1 || true
ip link set wlan0 up 2>&1 || true
sleep 3
ip link show wlan0 2>&1 || true
echo "=== dmesg latest ath11k ==="
dmesg | grep -iE "ath11k|wlan0" | tail -n 15
echo "=== scan wifi ==="
timeout 8 iw dev wlan0 scan 2>&1 | grep -E "SSID:|signal:" | head -n 25
