export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls /etc/init/*mojo*
cat /etc/init/mojo_service_manager.conf 2>/dev/null | head -n 40
initctl start mojo_service_manager 2>&1
sleep 3
initctl status mojo_service_manager
ls -la /run/mojo/ /run/cros_mojo_service_manager/ /var/run/mojo/ 2>/dev/null
tail -n 5 /tmp/startup.log /var/log/messages 2>/dev/null | grep -i mojo
