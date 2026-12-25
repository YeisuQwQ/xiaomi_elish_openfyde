import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== touch bridge status ==="
initctl status elish-ts-bridge 2>/dev/null || true
ps -eo pid,args | grep -E "elish-ts-bridge|ts_typea" | grep -v grep

echo "=== input devices ==="
for e in /dev/input/event*; do
  nm=$(cat /sys/class/input/$(basename $e)/device/name 2>/dev/null)
  echo "$e: $nm"
done
udevadm info --query=property --name=/dev/input/event6 2>/dev/null

echo "=== chrome input fds ==="
for p in /proc/[0-9]*; do
  comm=$(cat $p/comm 2>/dev/null)
  if [ "$comm" = "chrome" ]; then
    for fd in $(ls $p/fd 2>/dev/null); do
      tgt=$(readlink $p/fd/$fd 2>/dev/null)
      case "$tgt" in /dev/input/event*) echo "chrome pid ${p#/proc/} -> $tgt";; esac
    done
  fi
done

echo "=== touch_device_manager in current chrome logs ==="
grep -h -E "touch_device_manager" /var/log/ui/ui.LATEST 2>/dev/null | grep -E "Matched|Unmatched|Received device" | tail -n 12
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
