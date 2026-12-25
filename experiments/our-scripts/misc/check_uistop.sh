export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl status ui
initctl list | grep -iE "ui|session|pre-stop|reboot|halt"
dmesg | grep "init:" | tail -n 10
bash /usr/share/cros/init/ui-pre-start 2>&1 | tail -n 15
echo "pre-start exit=$?"
