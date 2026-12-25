export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /var/log/ui/
for f in /var/log/ui/ui.*; do echo "=== $f ==="; tail -n 8 "$f"; done
dmesg | grep "init: ui" | tail -n 10
