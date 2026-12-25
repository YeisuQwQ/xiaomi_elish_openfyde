import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo 'SUBSYSTEM=="input", ENV{ID_INPUT_TOUCHSCREEN}="1"' > /tmp/empty
cat > /etc/udev/rules.d/98-elis-touch-all.rules <<'EOF'
SUBSYSTEM=="input", KERNEL=="event[0-9]*", ATTRS{name}=="ElisTouchScreen", ENV{ID_INPUT_TOUCHSCREEN}="1", ENV{ID_INPUT_TABLET}="1", ENV{ID_INPUT_TOUCHPAD}="", ENV{ID_INPUT_WIDTH_MM}="151", ENV{ID_INPUT_HEIGHT_MM}="243"
EOF
udevadm control --reload-rules
udevadm trigger --action=change /sys/class/input/event5
sleep 2
udevadm info --query=property --name=/dev/input/event5

# Restart ui cleanly via Upstart (native dbus & powerd & shill & wpa all stay running!)
pkill -9 frecon 2>/dev/null || true
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
grep -h -E "touch_device_manager" /var/log/ui/ui.LATEST 2>/dev/null | grep -E "Matched|Received device|Unmatched" | head -n 10
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, se = c.exec_command(cmd, timeout=35)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:300])
c.close()
