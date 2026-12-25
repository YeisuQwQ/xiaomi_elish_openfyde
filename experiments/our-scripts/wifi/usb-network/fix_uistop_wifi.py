import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=40):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Make ui-post-stop instant so upstart never gets stuck in post-stop
cat > /usr/share/cros/init/ui-post-stop <<'EOF'
#!/bin/sh
exit 0
EOF
chmod 755 /usr/share/cros/init/ui-post-stop
pkill -9 -f ui-post-stop 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
initctl stop ui 2>/dev/null || true
initctl reload-configuration 2>/dev/null || true

# Start powerd (needed by session_manager)
initctl start powerd 2>/dev/null || true
sleep 2
pkill -9 frecon 2>/dev/null || true
initctl start ui 2>&1
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui

# Check display output
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 5

# WiFi scan directly via standalone wpa_supplicant ctrl interface (in parallel to shill is fine for testing, or query shill device node /org/chromium/flimflam/device/*)
echo "=== shill device objects ==="
for d in /org/chromium/flimflam/device/wifi_*; do :; done
for d in $(ls -d /sys/class/net/* 2>/dev/null); do echo "$d"; done
# List actual D-Bus object paths exported by shill via introspect on / and recursive search? Use GetManagedObjects raw:
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.ObjectManager.GetManagedObjects 2>&1 | head -n 40
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 4
'''
o, e = run(cmd, t=50)
print(o)
if e:
    print('STDERR:', e[:300])
c.close()
