export PATH=/usr/bin:/bin:/usr/sbin:/sbin
tail -n 35 /var/log/ui/ui.LATEST
echo "=== dmesg last 15 init messages ==="
dmesg | grep "init:" | tail -n 15
