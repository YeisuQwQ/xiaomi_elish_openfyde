import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=40):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# 1. WiFi via shill ObjectManager (org.freedesktop.DBus.ObjectManager GetManagedObjects)
echo "=== WiFi devices seen by shill ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.ObjectManager.GetManagedObjects 2>&1 | grep -E 'object path|Type|Mode|ScanResults|BSS|Name|Provider|Configured' | head -n 40

# Start powerd before ui (critical for session_manager)
initctl start powerd >/dev/null 2>&1 || true
sleep 2
pkill -9 frecon >/dev/null 2>&1 || true
initctl stop ui >/dev/null 2>&1 || true
sleep 1
pkill -9 session_manager >/dev/null 2>&1 || true
pkill -9 chrome >/dev/null 2>&1 || true
sleep 1
rm -f /var/log/ui/ui.LATEST

# Use native initctl start ui (runs tmpfiles + env properly)
initctl start ui
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd >/dev/null 2>&1 || true
initctl status ui
initctl status elish-ts-bridge
initctl status shill
initctl status wpasupplicant

ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 8
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 6

echo "=== WiFi scan results now visible in shill? ==="
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.ObjectManager.GetManagedObjects 2>&1 | grep -E '"ssid"|"type"|"connectable"|"auto_connect"' | head -n 25
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 4
'''
o, e = run(cmd, t=60)
print(o)
if e:
    print('STDERR:', e[:300])
c.close()
