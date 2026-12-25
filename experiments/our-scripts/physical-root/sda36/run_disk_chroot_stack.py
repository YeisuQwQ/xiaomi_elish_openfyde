import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Prepare physical root startup script (run inside chroot with private /run, shared network)
inner_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# Disable UFS suspend permanently
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true

# Disable kernel suspend capability for powerd attempts
echo 0 > /sys/power/mem_sleep 2>/dev/null || true

# Mount proc/sys/dev if not mounted (outer bind handles most, but /run is private tmpfs)
mkdir -p /run /tmp /var/log/ui /var/lib/dbus /run/dbus /run/mojo /run/session_manager /run/wpa_supplicant /var/lib/wpa_supplicant /run/namespaces /run/cryptohome/ephemeral_mount
chmod 1777 /tmp

# Important for cryptohome namespace mounter and session_manager: mnt_chrome must be plain writable file!
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Start touch bridge (uses host udev? No, create udev rules and run udevd? Chrome reads udev database via libudev; /run/udev is private empty -> Chrome won't know udev properties for ElisTouchScreen!)
# Solution: bind-mount outer /run/udev into chroot's /run/udev so libudev in Chrome sees udev attributes of ElisTouchScreen!
if [ -d /outer_run/udev ]; then
  mount --bind /outer_run/udev /run/udev 2>/dev/null || true
fi

# Start touch bridge AFTER /run/udev is bound so uinput device gets tagged
if [ -x /usr/sbin/elish-ts-bridge ]; then
  setsid /usr/sbin/elish-ts-bridge >/tmp/tsbridge.log 2>&1 </dev/null &
fi
sleep 2

# Load WiFi driver modules
/sbin/modprobe ath11k_pci 2>/dev/null || insmod /lib/modules/7.3.0-elish-arm64+/kernel/drivers/net/wireless/ath/ath11k/ath11k.ko 2>/dev/null || true
/sbin/modprobe ath11k_pci 2>/dev/null || true
sleep 2
for i in 1 2 3 4 5 6 7 8 9 10; do
  mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
  if [ -n "$mac" ]; then
    ip link set wlan0 down 2>/dev/null || true
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true
    break
  fi
  sleep 1
done

# Start dbus-daemon on our private /run/dbus
dbus-daemon --system --fork >/tmp/dbus.log 2>&1 || true
sleep 2

# Start mojo_service_manager
setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
sleep 2

# Start powerd via minijail0 native config (not Upstart job needed, run binary with proper user)
mkdir -p /var/log/power_manager /var/lib/power_manager /run/power_manager
printf 'true\n' > /var/lib/power_manager/disable_idle_suspend 2>/dev/null || true
# powerd uses minijail0 -u power -g power -> use native minijail config:
setsid minijail0 --config /usr/share/minijail/powerd.conf -- /usr/bin/powerd >/tmp/powerd.log 2>&1 </dev/null &
sleep 2

# Start cryptohomed via minijail0 (native config) with private /run/cryptohome
mkdir -p /run/cryptohome /var/lib/chronos
chown -R root:root /run/cryptohome 2>/dev/null || true
chmod 0700 /run/cryptohome
# Use native minijail for cryptohomed without tpm wait:
setsid /usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 >/tmp/cryptohomed.log 2>&1 </dev/null &
sleep 3

# Create chromeos_startup config files: run chromeos_startup quickly (it creates /run/chromeos-config; allow exit code 134)
# Ensure /run/chromeos-config dir exists and run chromeos_startup with timeout:
timeout 8 chromeos_startup --verbosity=1 --encrypted_stateful >/run/cs.log 2>&1 || true

# Restart cryptohomed after chromeos_startup (chromeos_startup may mount tmpfs over /home/chronos? Check and bind physical stateful!)
# Ensure /mnt/stateful_partition and /home/chronos and /var are on physical root (they ARE on /newroot ext4!) or loop ext4 for stateful:
mkdir -p /mnt/stateful_partition /usr/local
if ! mount | grep -q "stateful_partition"; then
  if [ ! -f /usr/local/stateful.ext4 ]; then
    dd if=/dev/zero of=/usr/local/stateful.ext4 bs=1M count=1024 status=none
    mkfs.ext4 -q -F /usr/local/stateful.ext4
  fi
  mount -o loop /usr/local/stateful.ext4 /mnt/stateful_partition 2>/dev/null || true
fi

# Ensure mnt_chrome is plain file (chromeos_startup tmpfiles may touch it)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome
mkdir -p /run/session_manager /var/log/ui /var/log/chrome /var/spool/support
pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true

# Run session_manager directly via minijail0 (proven command) with LSB_RELEASE env and private DBUS_SYSTEM_BUS_ADDRESS (same path /run/dbus/system_bus_socket inside chroot)
export LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"
export UI_LOG_DIR=/var/log/ui
export UI_LOG_FILE=ui.LATEST
rm -f /var/log/ui/ui.LATEST
setsid minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >/var/log/ui/sm-disk.log 2>&1 </dev/null &

# Keep UFS awake and brightness at 2047 forever, and write status to /usr/local/disk-status.log
(
  while true; do
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    sleep 2
  done
) >/dev/null 2>&1 &

echo "DISK_CHROOT_STACK_LAUNCHED"
'''

outer_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# Keep USB network alive in outer RAM system via a loop that ONLY touches usb0 (never touches wlan0/shill)
(
  while true; do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    sleep 2
  done
) >/dev/null 2>&1 &

# Write inner script into physical root /usr/local/start-disk-stack.sh
mkdir -p /newroot/usr/local
cat > /newroot/usr/local/start-disk-stack.sh <<'INNER_EOF'
''' + inner_sh + '''INNER_EOF
chmod 755 /newroot/usr/local/start-disk-stack.sh

# Make sure /newroot has live kernel mountpoints (already mounted earlier, ensure fresh)
mount --bind /dev /newroot/dev 2>/dev/null || true
mount --bind /dev/pts /newroot/dev/pts 2>/dev/null || true
mount --bind /proc /newroot/proc 2>/dev/null || true
mount --bind /sys /newroot/sys 2>/dev/null || true

# Start inner stack inside chroot with private mount namespace and private /run (keep /run/udev bind so libudev works)
setsid unshare -m /bin/sh -c '
  mount --make-rprivate /
  mkdir -p /newroot/run /newroot/outer_run
  # Keep existing /run/udev accessible: outer /run/udev is at /run/udev
  # We mount tmpfs on /newroot/run, and bind outer /run/udev via old_root path
  mkdir -p /newroot/oldroot
  # Bind /run/udev to /newroot/outer_run_udev first then after chroot mount --bind
  mount -t tmpfs tmpfs /newroot/run
  mkdir -p /newroot/run/udev
  mount --bind /run/udev /newroot/run/udev
  chroot /newroot /usr/local/start-disk-stack.sh > /newroot/usr/local/disk-launch.log 2>&1
' >/dev/null 2>&1 </dev/null &
echo "LAUNCHED_DETACHED"
'''

sftp = c.open_sftp()
with sftp.file('/tmp/run_phys_stack.sh', 'w') as f:
    f.write(outer_sh)
sftp.close()

_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; sh /tmp/run_phys_stack.sh >/tmp/phys_launch_out.txt 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

import time
time.sleep(30)

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /newroot/usr/local/disk-launch.log 2>/dev/null
echo "=== mounts on sda36 ==="
mount | grep sda36
echo "=== DRM owner ==="
cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2
echo "=== CDP ==="
curl -s --max-time 4 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
echo "=== chrome sm log tail ==="
tail -n 8 /newroot/var/log/ui/sm-disk.log 2>/dev/null
'''
_, so2, _ = c2.exec_command(cmd, timeout=20)
print(so2.read().decode('utf-8', 'replace'))
c2.close()
