import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Ensure touch bridge running & udev rules applied
pgrep -f "elish-ts-bridge" >/dev/null || (setsid /usr/sbin/elish-ts-bridge >/tmp/tsb_now.log 2>&1 </dev/null &)
sleep 1
for e in /sys/class/input/event*; do
  if grep -q "^ElisTouchScreen" "$e/device/name" 2>/dev/null; then
    ev=$(basename $e)
    echo "Bridge device: $ev"
    udevadm test /sys/class/input/$ev 2>&1 | grep "ID_INPUT" | head -n 5
    udevadm trigger --action=change "$e" 2>/dev/null || true
  fi
done
sleep 1
# Check which input devices Chrome main process opened
MAIN=$(ps -eo pid,args | grep "/opt/google/chrome/chrome" | grep -v "type=" | grep -v grep | awk '{print $1}' | head -n 1)
echo "Main chrome=$MAIN"
ls -l /proc/$MAIN/fd 2>/dev/null | grep -E "event5|Elis" || ls -l /proc/$MAIN/fd 2>/dev/null | grep input

# Check cryptohomed running & start stderr capture? cryptohomed already running from earlier (PID 1576). Check if cryptohome-namespace-mounter is original binary:
ls -la /usr/sbin/cryptohome-namespace-mounter*
file /usr/sbin/cryptohome-namespace-mounter | head -n 1

# Ensure WiFi is up with MAC so user can also connect WiFi
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Ensure USB RNDIS stays alive & brightness stays max (persistent loop, doesn't touch WiFi or shill)
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
setsid /bin/sh -c 'while true; do echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null; ip link set usb0 up 2>/dev/null; ip addr add 10.77.0.1/24 dev usb0 2>/dev/null; echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null; sleep 2; done' >/dev/null 2>&1 </dev/null &
echo PREP_DONE
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c.close()
