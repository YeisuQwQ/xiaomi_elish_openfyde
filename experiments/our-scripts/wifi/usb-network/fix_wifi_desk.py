import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=30):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

# 1. Why session_manager exited:
o, e = run('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 20 /var/log/ui/ui-manual.log 2>/dev/null; ls -la /usr/sbin/mojo_service_manager /usr/bin/mojo_service_manager; ps -eo pid,args | grep mojo_service | grep -v grep')
print('DIAG 1:\n', o)

# 2. Fix WiFi MAC before restarting shill & wpasupplicant (with usb0 IP preservation!)
cmd_wifi = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Keep usb0 protected with explicit /32 route exception later, first set wlan0 MAC
ip link set wlan0 down 2>/dev/null || true
ip link set dev wlan0 address 02:11:22:33:44:55 2>&1
ip link set wlan0 up 2>&1
ip link show wlan0

# Restart wpasupplicant cleanly via initctl (it uses -u -O/run/wpa_supplicant)
initctl stop wpasupplicant 2>/dev/null || true
pkill -9 wpa_supplicant 2>/dev/null || true
sleep 1
mkdir -p /run/wpa_supplicant
initctl start wpasupplicant 2>&1
sleep 2

# Restart shill so it rediscovers wlan0; before restarting, save usb0 IP and reapply immediately after
initctl stop shill 2>/dev/null || true
pkill -9 shill 2>/dev/null || true
sleep 1
ip link set usb0 up
ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
initctl start shill 2>&1
sleep 2
# Re-apply usb0 IP and bring back sshd if needed
ip link set usb0 up
ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

# Check shill Devices via dbus using correct ObjectManager or flimflam introspection
for p in / /org/chromium/flimflam /org/chromium/flimflam/manager; do
  r=$(dbus-send --system --print-reply --dest=org.chromium.flimflam "$p" org.freedesktop.DBus.Properties.Get string:org.chromium.flimflam.Manager string:Devices 2>&1)
  echo "PATH $p => $r" | head -n 5
done

# Start powerd, cryptohomed, mojo
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
sleep 2

# Also start dbus properly via initctl? Check if dbus-daemon running:
ps -eo pid,args | grep dbus-daemon | grep -v grep
# Start session_manager directly with clean command:
initctl stop boot-splash 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
nohup setsid minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager > /var/log/ui/ui-direct.log 2>&1 < /dev/null &
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 6
tail -n 5 /var/log/ui/ui-direct.log
'''
o, e = run(cmd_wifi, t=55)
print('WIFI & UI:\n', o)
if e:
    print('STDERR:', e[:300])
c.close()
