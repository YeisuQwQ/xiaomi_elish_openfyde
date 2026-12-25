import paramiko
import time

inner = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"

mount -t proc proc /proc 2>/dev/null || true
mount -t sysfs sysfs /sys 2>/dev/null || true
mount --bind /dev /dev 2>/dev/null || true

echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true

mkdir -p /run /tmp /var/log/ui /var/log/chrome /var/lib/dbus /run/dbus /run/mojo /run/session_manager /run/wpa_supplicant /var/lib/wpa_supplicant /run/namespaces /run/cryptohome/ephemeral_mount /var/spool/support
chmod 1777 /tmp
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

/usr/sbin/elish-ts-bridge >/usr/local/log_ts.log 2>&1 &
sleep 1

dbus-daemon --system --fork >/usr/local/log_dbus.log 2>&1 || true
sleep 2

/usr/bin/mojo_service_manager >/usr/local/log_mojo.log 2>&1 &
sleep 2

# Run powerd directly (without minijail first to see if it stays alive; powerd binary runs as root fine if dbus policy allows)
/usr/bin/powerd >/usr/local/log_powerd.log 2>&1 &
sleep 3

# Run cryptohomed with chromeos_startup's prerequisites
/usr/sbin/cryptohomed --noclose --direncryption --fscrypt_v2 >/usr/local/log_chd.log 2>&1 &

# WiFi modules and MAC
/sbin/modprobe ath11k_pci 2>/dev/null || true
sleep 2
ip link set wlan0 down 2>/dev/null || true
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Run chromeos_startup to generate /run/chromeos-config (needs stateful partition? Use --no-encrypted-stateful if needed, or timeout)
timeout 8 chromeos_startup --verbosity=1 --encrypted_stateful >/usr/local/log_cs.log 2>&1 || true

# Verify mnt_chrome is plain file and not tmpfiles failed
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

# Run session_manager and keep log in /usr/local/
exec /sbin/session_manager >> /usr/local/log_sm.log 2>&1
'''

wrapper = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Kill previous background scripts cleanly by matching exact file path in args via python to avoid killing self
python3 - <<'PY'
import os, signal
me = os.getpid()
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    p = int(pid)
    if p in (1, me, os.getppid()): continue
    try:
        cmd = open(f'/proc/{p}/cmdline', 'rb').read().decode(errors='replace')
    except Exception:
        continue
    if 'start-disk-stack.sh' in cmd or 'session_manager' in cmd or cmd.startswith('chroot /newroot') or '/opt/google/chrome/chrome' in cmd:
        try: os.kill(p, 9)
        except Exception: pass
PY

mkdir -p /newroot/usr/local /newroot/run
unshare -m /bin/sh -c '
  mount --make-rprivate /
  mount -t tmpfs tmpfs /newroot/run
  mkdir -p /newroot/run/udev
  mount --bind /run/udev /newroot/run/udev
  chroot /newroot /bin/sh /usr/local/inner_run.sh > /newroot/usr/local/inner_run_outer.log 2>&1
' >/dev/null 2>&1 &
echo "WRAPPER_DONE"
'''

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/newroot/usr/local/inner_run.sh', 'w') as f:
    f.write(inner)
sftp.chmod('/newroot/usr/local/inner_run.sh', 0o755)
with sftp.file('/tmp/wrap_run.sh', 'w') as f:
    f.write(wrapper)
sftp.chmod('/tmp/wrap_run.sh', 0o755)
sftp.close()

_, ch_so, _ = c.exec_command('sh /tmp/wrap_run.sh >/tmp/wrap_out.log 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

time.sleep(28)

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== inner_run_outer.log ==="
cat /newroot/usr/local/inner_run_outer.log 2>/dev/null
echo "=== log_sm.log ==="
cat /newroot/usr/local/log_sm.log 2>/dev/null | tail -n 10
echo "=== log_powerd.log ==="
tail -n 8 /newroot/usr/local/log_powerd.log 2>/dev/null
echo "=== log_cs.log ==="
tail -n 10 /newroot/usr/local/log_cs.log 2>/dev/null
echo "=== ui.LATEST ==="
tail -n 8 /newroot/var/log/ui/ui.LATEST 2>/dev/null
echo "=== dri & cdp ==="
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c2.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c2.close()
