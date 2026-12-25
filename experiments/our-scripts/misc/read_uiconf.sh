export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /etc/init/ui.conf | sed -n '50,140p'
echo "=== check CHROME_COMMAND_FLAG or flags in /etc ==="
ls -la /etc/chrome* /run/chrome* 2>/dev/null
