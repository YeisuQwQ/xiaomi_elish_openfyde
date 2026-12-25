#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

# Check ElisTouchScreen udev properties & event number
for e in /dev/input/event*; do
  nm=$(cat /sys/class/input/$(basename $e)/device/name 2>/dev/null)
  if [ "$nm" = "ElisTouchScreen" ]; then
    echo "Bridge device is $e"
    udevadm info --query=property --name=$e 2>/dev/null
    # Force apply udev rules in case rule didn't match earlier
    udevadm test $e 2>&1 | grep -E "ID_INPUT|run:" | head -n 10
  fi
done

# Check which eventN files Chrome main process opened
MAIN_PID=$(ps -eo pid,args | grep "/opt/google/chrome/chrome" | grep -v "type=" | grep -v grep | awk '{print $1}' | head -n 1)
echo "Main chrome pid: $MAIN_PID"
ls -l /proc/$MAIN_PID/fd 2>/dev/null | grep input

# Ensure cryptohome namespace reference bound and dirs exist for guest vault
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
P1NS=$(readlink /proc/1/ns/mnt)
TP=""
for p in $(ls /proc | grep -E '^[0-9]+$'); do
  ns=$(readlink /proc/$p/ns/mnt 2>/dev/null)
  if [ -n "$ns" ] && [ "$ns" != "$P1NS" ]; then TP=$p; break; fi
done
[ -z "$TP" ] && TP=1
touch /run/namespaces/mnt_chrome
mount --bind /proc/$TP/ns/mnt /run/namespaces/mnt_chrome 2>/dev/null || true
mount | grep mnt_chrome

mkdir -p /run/daemon-store /run/daemon-store-cache /var/lib/chronos /home/user /home/root /run/cryptohome/ephemeral_mount
chmod 0755 /run/daemon-store /run/daemon-store-cache /var/lib/chronos

# Restore pristine cryptohome-namespace-mounter binary if wrapped (it is .real)
if [ -f /usr/sbin/cryptohome-namespace-mounter.real ]; then
  cp -f /usr/sbin/cryptohome-namespace-mounter.real /usr/sbin/cryptohome-namespace-mounter
  chmod 755 /usr/sbin/cryptohome-namespace-mounter
fi

# Ensure cryptohomed is running
initctl status cryptohomed | grep -q running || initctl start cryptohomed
sleep 2
initctl status cryptohomed
