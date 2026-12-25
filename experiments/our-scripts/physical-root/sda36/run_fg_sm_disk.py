import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Launch foreground test in unshare -m + chroot, capture stdout/stderr directly to a physical root file so it persists!
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Kill stale bash from old script (9441)
kill -9 9441 2>/dev/null || true

# Run a fresh persistent chroot shell in background (keeps mount namespace alive), then run session_manager inside it and write all output to physical root /usr/local/sm-trace.log
unshare -m /bin/sh -c '
  mount --make-rprivate /
  mount -t tmpfs tmpfs /newroot/run 2>/dev/null || true
  mkdir -p /newroot/run/udev /newroot/run/dbus /newroot/run/namespaces /newroot/run/session_manager /newroot/run/mojo
  mount --bind /run/udev /newroot/run/udev 2>/dev/null || true
  touch /newroot/run/namespaces/mnt_chrome; chmod 666 /newroot/run/namespaces/mnt_chrome

  # Start touch bridge, dbus, mojo, powerd in this SAME namespace
  chroot /newroot /bin/sh -c "
    export PATH=/usr/bin:/bin:/usr/sbin:/sbin
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    /usr/sbin/elish-ts-bridge >/tmp/ts.log 2>&1 &
    dbus-daemon --system --fork >/tmp/dbus.log 2>&1
    /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 &
    /usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 >/tmp/chd.log 2>&1 &
    # Run powerd directly WITHOUT minijail (as root powerd handles its own drop? Check binary options, run with minijail from config)
    minijail0 --config /usr/share/minijail/powerd.conf -- /usr/bin/powerd >/tmp/powerd.log 2>&1 &
    sleep 4
    # Run session_manager in foreground for 15s capturing stderr & exit code!
    export LSB_RELEASE=\"16700.56.23.11\"
    minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c \"all=ep\" -B 3 -- /sbin/session_manager > /usr/local/sm_fg.log 2>&1 &
    SMPID=\$!
    sleep 15
    ps -ef | grep -E \"session_manager|chrome\" | head -n 10 >> /usr/local/sm_fg.log
    cat /sys/kernel/debug/dri/0/state | grep \"allocated by\" >> /usr/local/sm_fg.log 2>/dev/null
  "
  # Keep namespace alive via infinite sleep so services keep running!
  while true; do sleep 60; done
' >/dev/null 2>&1 </dev/null &
echo "Started fresh persistent namespace"
sleep 20
echo "=== sm_fg.log ==="
cat /newroot/usr/local/sm_fg.log 2>/dev/null
echo "=== dri owner ==="
cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=45)
print(so.read().decode('utf-8', 'replace'))
c.close()
