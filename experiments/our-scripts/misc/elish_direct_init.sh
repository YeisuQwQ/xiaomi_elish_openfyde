#!/bin/sh
# Direct minimal init on physical rootfs /dev/sda36
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

mount -t devtmpfs devtmpfs /dev 2>/dev/null || true
mount -t devpts devpts /dev/pts 2>/dev/null || mkdir -p /dev/pts && mount -t devpts devpts /dev/pts 2>/dev/null || true
mount -t proc proc /proc 2>/dev/null || true
mount -t sysfs sysfs /sys 2>/dev/null || true
mount -t tmpfs tmpfs /run 2>/dev/null || true
mount -t tmpfs tmpfs /tmp 2>/dev/null || true
mount -t cgroup cgroup /sys/fs/cgroup 2>/dev/null || true
mount -t cgroup -o cpu cgroup /sys/fs/cgroup/cpu 2>/dev/null || true
mount -t cgroup -o freezer cgroup /sys/fs/cgroup/freezer 2>/dev/null || true

echo 8 > /proc/sys/kernel/printk
echo "ELISH DIRECT INIT STARTED" > /dev/kmsg

LOG=/var/log/elish-init.log
mkdir -p /var/log /run/dbus /var/lib/dbus /run/mojo /run/session_manager /run/namespaces /run/wpa_supplicant /var/lib/wpa_supplicant /run/sshd /var/lib/shill /home/.shadow /run/cryptohome/ephemeral_mount /var/log/ui
log() { echo "[elish-init] $*" >> "$LOG"; echo "[elish-init] $*" >> /dev/kmsg; }
log "started PID=$$ root=$(mount | head -n 2)"

# Keep UFS awake forever in background
(
  while true; do
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    sleep 2
  done
) >/dev/null 2>&1 &

# Start USB RNDIS and SSH immediately so PC can connect!
log "bringing up RNDIS gadget"
/usr/local/sbin/elish-rndis-up >> "$LOG" 2>&1 || true
sleep 2
ip link set usb0 up >> "$LOG" 2>&1 || true
ip addr add 10.77.0.1/24 dev usb0 >> "$LOG" 2>&1 || true
chmod 0755 /run/sshd /var/run/sshd 2>/dev/null || true
[ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -A >> "$LOG" 2>&1 || true
/usr/sbin/sshd -p 22 -o PermitRootLogin=yes -o PasswordAuthentication=yes >> "$LOG" 2>&1 || true
log "sshd started"

# Load WiFi modules and set MAC
log "loading WiFi modules"
/sbin/modprobe ath11k_pci >> "$LOG" 2>&1 || true
sleep 3
for i in 1 2 3 4 5 6 7 8 9 10; do
  mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
  if [ -n "$mac" ] && [ "$mac" != "00:00:00:00:00:00" ]; then break; fi
  ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
  sleep 1
done
ip link set wlan0 up 2>/dev/null || true
log "wlan0 MAC=$(cat /sys/class/net/wlan0/address 2>/dev/null)"

# Start dbus-daemon
log "starting dbus"
dbus-daemon --system --fork >> "$LOG" 2>&1 || true
sleep 2

# Start touch bridge
log "starting touch bridge"
/usr/sbin/elish-ts-bridge >/var/log/ts-bridge.log 2>&1 &
sleep 2

# Start mojo_service_manager
log "starting mojo"
/usr/bin/mojo_service_manager >/var/log/mojo.log 2>&1 &
sleep 2

# Start powerd
log "starting powerd"
mkdir -p /var/lib/power_manager /run/power_manager
echo "true" > /var/lib/power_manager/disable_idle_suspend 2>/dev/null || true
minijail0 --config /usr/share/minijail/powerd.conf -- /usr/bin/powerd >/var/log/powerd.log 2>&1 &
sleep 3

# Start wpasupplicant and shill via native minijail configs (so D-Bus policies accept their users)
log "starting wpasupplicant & shill"
chown -R wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || true
chown -R shill:shill /var/lib/shill 2>/dev/null || true
if [ -f /usr/share/minijail/wpa_supplicant.conf ]; then
  minijail0 --config /usr/share/minijail/wpa_supplicant.conf -- /usr/sbin/wpa_supplicant -u >/var/log/wpa.log 2>&1 &
else
  minijail0 -u wpa -g wpa -G -n -- /usr/sbin/wpa_supplicant -u >/var/log/wpa.log 2>&1 &
fi
sleep 2
# Start shill with native wrapper user/caps
minijail0 -u shill -g shill -G -n -B 20 -c 800003de0 --ambient -i -- /usr/bin/shill >/var/log/shill.log 2>&1 &
sleep 3

# Start cryptohomed
log "starting cryptohomed"
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome
/usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 >/var/log/cryptohomed.log 2>&1 &
sleep 4

# Run chromeos_startup to create /run/chromeos-config (timeout 10s, tolerate non-zero exit)
log "running chromeos_startup for config"
timeout 10 chromeos_startup --verbosity=1 --encrypted_stateful >/var/log/chromeos_startup.log 2>&1 || true
log "chromeos_startup finished, restarting cryptohomed cleanly if needed"

# Ensure mnt_chrome is plain writable file AFTER chromeos_startup tmpfiles ran
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Kill frecon and launch session_manager
pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
log "launching session_manager"

export LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"
export UI_LOG_DIR=/var/log/ui
export UI_LOG_FILE=ui.LATEST

# Reap zombies forever (PID 1 duty)
(
  while true; do
    sleep 10
    pkill -9 frecon 2>/dev/null || true
  done
) >/dev/null 2>&1 &

# Run session_manager in loop so if it crashes we see every crash in log and screen stays alive
while true; do
  log "session_manager starting..."
  LSB_RELEASE="$LSB_RELEASE" minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >>/var/log/ui/direct-sm.log 2>&1
  log "session_manager exited rc=$? - restarting in 3s"
  sleep 3
done
