import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat > /etc/init/mojo_service_manager.conf <<'EOF'
description "Mojo service manager (clean exec)"
start on manual-start-mojo
stop on stopping boot-services
respawn
respawn limit 5 10
exec /usr/bin/mojo_service_manager
EOF
initctl stop mojo_service_manager 2>/dev/null || true
pkill -9 mojo_service_manager 2>/dev/null || true
sleep 1
rm -f /run/mojo/service_manager.sock
initctl reload-configuration 2>/dev/null || true
initctl start mojo_service_manager 2>&1
sleep 4
pgrep -x mojo_service_manager && echo "MOJO ALIVE" || echo "MOJO STILL DEAD"
ls -la /run/mojo/

# Now restart ui cleanly - it will stay up once mojo is alive!
pkill -9 frecon 2>/dev/null || true
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2
rm -f /var/log/ui/ui.LATEST
initctl start ui 2>&1
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
pgrep -x mojo_service_manager >/dev/null && echo "MOJO STILL ALIVE AFTER 15S" || echo "MOJO DIED"
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 3
grep -E "Matched|Received device|Test-modeset|Modeset" /var/log/ui/ui.LATEST 2>/dev/null | head -n 12
'''
_, so, se = c.exec_command(cmd, timeout=40)
print(so.read().decode('utf-8', 'replace'))
c.close()
