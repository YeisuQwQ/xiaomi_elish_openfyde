import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Kill RAM chrome/session_manager without blocking Upstart (use initctl stop with & or timeout 3)
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
timeout 3 initctl stop ui 2>/dev/null || true
timeout 3 initctl stop session_manager 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true
# Also kill RAM powerd/cryptohomed/dbus? No - keep RAM dbus and network up so we don't lose SSH; chroot will run its own dbus on /run/dbus inside chroot's mount namespace!
# Use unshare -m to give physical chroot its OWN clean /run so its Upstart/dbus/sockets don't conflict with outer RAM Upstart!
cat > /tmp/launch_disk_env.sh <<'EOF'
#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
unshare -m /bin/sh -c '
  mount --make-rprivate /
  mount /dev/sda36 /newroot 2>/dev/null || true
  mount --rbind /dev /newroot/dev
  mount --make-rslave /newroot/dev
  mount -t tmpfs tmpfs /newroot/run
  mount -t proc proc /newroot/proc
  mount -t sysfs sysfs /newroot/sys
  mount -t debugfs debugfs /newroot/sys/kernel/debug 2>/dev/null || true
  mount -t configfs configfs /newroot/sys/kernel/config 2>/dev/null || true

  # Copy minimal /run/udev data so input/GPU device permissions work, and bind cgroup tmpfs
  mkdir -p /newroot/run/udev /newroot/run/session_manager /newroot/var/log/ui
  mount --rbind /sys/fs/cgroup /newroot/sys/fs/cgroup 2>/dev/null || true

  exec chroot /newroot /bin/sh -c "
    export PATH=/usr/bin:/bin:/usr/sbin:/sbin
    # Keep USB RNDIS interface alive inside chroot so WiFi/ssh could even share? Better: keep usb0 configured!
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

    # Disable system suspend via logind/powerd & set wake lock
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true

    # Load UFS module & ath11k wifi modules from physical root module tree
    insmod /lib/modules/7.3.0-elish-arm64+/extra/ufs/ufshcd-core.ko 2>/dev/null || true
    modprobe ath11k_pci 2>/dev/null || true
    sleep 3
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true

    # Start touch bridge in background
    setsid /usr/sbin/elish-ts-bridge >/tmp/tsbridge.log 2>&1 </dev/null &
    sleep 1

    # Start dbus-daemon inside physical root
    mkdir -p /run/dbus /var/lib/dbus
    dbus-daemon --system --fork 2>/dev/null || true
    # Add usb0 MAC? keep wlan0 MAC set
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true

    # Start wpasupplicant and shill via minijail/upstart rules: run native Upstart init in background for services? Simpler: run dbus-run-session services via minijail0 with D-Bus user groups!
    # Use native initctl by launching a private Upstart instance as PID 1 of a new PID namespace? Too complex.
    # Instead run native services with correct user via minijail0 & D-Bus config allows user wpasupplicant/shill:
    chown -R wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || mkdir -p /run/wpa_supplicant /var/lib/wpa_supplicant
    mkdir -p /var/lib/shill && chown shill:shill /var/lib/shill 2>/dev/null || true
    setsid /usr/sbin/wpa_supplicant -u -c /etc/wpa_supplicant/wpa_supplicant.conf >/tmp/wpa.log 2>&1 </dev/null &
    sleep 2

    # Run chromeos_startup once to create /run/chromeos-config
    timeout 15 chromeos_startup --verbosity=1 --encrypted_stateful >/run/cs.log 2>&1 || true

    # Start powerd via native Upstart? Powerd already running in outer RAM, Chrome session_manager talks to D-Bus system bus!
    # Inside chroot dbus-daemon is a NEW bus without powerd on it! So bind-mount outer /run/dbus and /run/mojo into chroot /run AFTER tmpfs mount!
    umount -l /run/dbus 2>/dev/null || true
    mkdir -p /run/dbus
  "
'
EOF
chmod 755 /tmp/launch_disk_env.sh
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print('prepared', flush=True)
c.close()
