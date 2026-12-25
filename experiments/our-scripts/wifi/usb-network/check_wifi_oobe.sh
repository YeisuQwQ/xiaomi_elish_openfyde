export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== 1. Network hardware on PCI / platform ==="
ls -la /sys/bus/pci/devices/ 2>/dev/null
for d in /sys/bus/pci/devices/*; do echo "$d: vendor=$(cat $d/vendor 2>/dev/null) device=$(cat $d/device 2>/dev/null) class=$(cat $d/class 2>/dev/null)"; done
echo "=== wlan / ath / wifi in dmesg ==="
dmesg | grep -iE "ath11k|qca|wcn|wlan|wifi|wi-fi|pcie" | tail -n 30

echo "=== 2. Kernel module support (CONFIG_MODULES) ==="
zcat /proc/config.gz 2>/dev/null | grep -E "CONFIG_MODULES|CONFIG_ATH11K|CONFIG_WLAN|CONFIG_CFG80211|CONFIG_MAC80211" || cat /proc/config.gz 2>/dev/null | head -c 0

echo "=== 3. Shill network status via dbus (network services / ethernet) ==="
ls /var/lib/shill/ 2>/dev/null
initctl status shill
initctl list | grep -iE "shill|network|wpa" | head -n 10
ip addr show 2>/dev/null | grep -E "^[0-9]+:|inet "

echo "=== 4. Chrome strings for Google API key message / guest mode / oobe skip ==="
grep -a -o -E -- "--[a-z0-9-]*(guest|oobe|wizard|bypass|signin|login|api-key|apikey)[a-z0-9-]*" /opt/google/chrome/chrome | sort -u | head -n 50
