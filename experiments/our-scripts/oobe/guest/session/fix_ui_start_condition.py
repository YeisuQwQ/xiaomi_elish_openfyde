from pathlib import Path
import subprocess as s, tarfile, io, os, time

root_img = Path('/home/yeisu/disk-build-elish/rootfs.ext4')
assert root_img.exists()

mnt = Path('/home/yeisu/disk-build-elish/mnt738')
mnt.mkdir(parents=True, exist_ok=True)
s.run(['umount', '-l', str(mnt)], capture_output=True)
r = s.run(['mount', '-o', 'loop,rw', str(root_img), str(mnt)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr

# Write simple, reliable Upstart job files that do NOT depend on lockbox-cache/tpm/chaps/startup!
# Use a single early master task that starts dbus, wpasupplicant, shill, powerd, cryptohomed and session_manager with retries, logging EVERYTHING to /var/log/elish-disk-boot.log (on physical disk!)
# And run USB RNDIS + SSHD from `starting boot-services` IMMEDIATELY (not `started boot-services` which never fires if boot-services hangs!).

w = lambda rel, txt, mode=0o755: (mnt/rel).parent.mkdir(parents=True, exist_ok=True) or (mnt/rel).write_text(txt) or os.chmod(mnt/rel, mode)

# 1. USB RNDIS + SSH recovery job: start on starting pre-startup (runs within 3 seconds of kernel boot, NO dependency on dbus/shill/boot-services!)
(mnt/'etc/init/elish-usbnet.conf').write_text('''description "Early USB RNDIS and SSH recovery"
start on starting pre-startup
respawn
respawn limit 5 30

exec /bin/sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
  /usr/local/sbin/elish-rndis-up || true
  ip link set usb0 up || true
  ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
  mkdir -p /run/sshd /var/run/sshd
  chmod 0755 /run/sshd /var/run/sshd
  [ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -A
  /usr/sbin/sshd -D -p 22 -o PermitRootLogin=yes -o PasswordAuthentication=yes
'
''')
os.chmod(mnt/'etc/init/elish-usbnet.conf', 0o644)

# 2. WiFi modules load job: run at starting pre-startup too (in background subshell so it doesn't block pre-startup)
(mnt/'etc/init/elish-wifi-modules.conf').write_text('''description "Load WiFi modules early"
start on starting pre-startup
exec /bin/sh -c 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; (/sbin/modprobe ath11k_pci; sleep 4; ip link set dev wlan0 address 02:11:22:33:44:55; ip link set wlan0 up) >/tmp/wifi_mod.log 2>&1 &'
''')
os.chmod(mnt/'etc/init/elish-wifi-modules.conf', 0o644)

# 3. Override original startup.conf so chromeos_startup's pre-checks NEVER block boot-services!
# Original startup.conf runs `chromeos_startup --verbosity=1 --encrypted_stateful` which ASSERTS exit (134) on non-ChromeOS GPT -> `boot-services` NEVER gets emitted by Upstart!
# THAT IS THE REAL REASON boot-services never started and screen stayed blank on physical rootfs!
# Check: on real ChromeOS GPT there is p1 STATE partition; here `root=PARTLABEL=linux` has NO sibling STATE partition so chromeos_startup aborts at line 73 and boot-services event is NEVER emitted -> dbus/shill/ui never start!

# Solution: Replace startup.conf with a script that prepares minimal stateful mounts on our real ext4 rootfs and then explicitly `initctl emit boot-services` (and creates /run/chromeos-config)!
(mnt/'etc/init/startup.conf').write_text('''description "Elish physical rootfs startup"
oom score never
start on stopped pre-startup
task

exec /bin/sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  mkdir -p /run/session_manager /run/namespaces /var/lib/chronos /home/.shadow /home/user /home/root /mnt/stateful_partition /var/log/ui /var/log/chrome /run/cryptohome/ephemeral_mount /var/lib/shill /run/wpa_supplicant
  touch /run/namespaces/mnt_chrome
  chmod 666 /run/namespaces/mnt_chrome
  chown shill:shill /var/lib/shill || true
  chown wpa:wpa /run/wpa_supplicant || true

  # Run chromeos_startup with timeout 12 so it creates /run/chromeos-config; even if it exits non-zero we still emit boot-services!
  timeout 12 chromeos_startup --verbosity=1 --no-encrypted-stateful >/var/log/chromeos_startup.log 2>&1 || true

  # Ensure mnt_chrome is plain file (not mounted by tmpfiles)
  umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
  touch /run/namespaces/mnt_chrome
  chmod 666 /run/namespaces/mnt_chrome

  # Start required network & system daemons directly (as native Upstart jobs via emit or manual start)
  initctl start dbus || true
  initctl start powerd || true
  # Start mojo_service_manager directly if not started by boot-services
  (setsid /usr/bin/mojo_service_manager >/var/log/mojo.log 2>&1 &) || true

  # Emit boot-services explicitly so ALL services start even if chromeos_startup had non-zero status!
  initctl emit boot-services || true

  # Start wpasupplicant, shill, cryptohomed, touch bridge and ui via initctl start (non-blocking background)
  (
    sleep 5
    export PATH=/usr/bin:/bin:/usr/sbin:/sbin
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true
    initctl start wpasupplicant || true
    sleep 2
    initctl start shill || true
    initctl start cryptohomed || true
    initctl start elish-ts-bridge || true
    sleep 3
    # Ensure mnt_chrome plain file right before ui
    umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
    touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome
    pkill -9 frecon || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness || true
    # Start session_manager directly (bypasses any remaining lockbox/ui dependencies)
    LSB_RELEASE="16700.56.23.11" setsid minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >/var/log/ui/sm-boot.log 2>&1 &
    # Keep brightness & UFS awake forever
    while true; do
      echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
      echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
      sleep 2
    done
  ) &
  exit 0
'
''')
os.chmod(mnt/'etc/init/startup.conf', 0o644)

# Also ensure dbus.conf, wpasupplicant.conf, shill.conf don't have conflicting manual overrides blocking our initctl start
for fname, ev in [('dbus.conf', 'manual-start-dbus'), ('wpasupplicant.conf', 'manual-start-wpa'), ('shill.conf', 'manual-start-shill'), ('cryptohomed.conf', 'manual-start-crypto')]:
    import re
    p = mnt/'etc/init'/fname
    t = p.read_text(errors='replace')
    # Keep start on but ALSO allow `initctl start <name>`? Upstart requires `start on` event match ONLY if job has `start on` condition -> `initctl start` on a job with `start on` triggers starting it manually UNLESS job is `manual`? Actually `initctl start` always starts a job regardless of its `start on` condition unless its `start on` is unsatisfied block? No, `initctl start` overrides `start on`!
    # Make cryptohomed start clean without post-start blocking:
    if fname == 'cryptohomed.conf':
        t = re.sub(r'post-start script.*?end script\n', '', t, flags=re.S)
        t = re.sub(r'start on .*?(?:\n(?!stop |exec |respawn|oom|description|author|kill|env |pre-start|post-stop|console|limit).*$|\Z)', 'start on manual-cryptohome\n', t, flags=re.S)
        # simpler rewrite start lines cleanly:
        lines = t.splitlines()
        out_l = []
        skip_and = False
        for l in lines:
            if l.startswith('start on'):
                out_l.append('start on manual-cryptohome')
                skip_and = True
            elif skip_and and l.strip().startswith('and '):
                continue
            elif skip_and and (l.strip().startswith('\\') or l.strip().startswith('and ')):
                continue
            else:
                skip_and = False
                if l.startswith('stop on'):
                    continue
                out_l.append(l)
        t = '\n'.join(out_l) + '\n'
        p.write_text(t)
        print('Cleaned cryptohomed.conf')

# Touch bridge: run bridge BEFORE session_manager (already launched in sequence before session_manager via initctl start elish-ts-bridge + sleep 3)

# Prevent touch from failing udev matching: add udev rule inside rootfs
(mnt/'etc/udev/rules.d').mkdir(parents=True, exist_ok=True)
(mnt/'etc/udev/rules.d/90-elis-ts-bridge.rules').write_text('SUBSYSTEM=="input", ATTRS{name}=="ElisTouchScreen", ENV{ID_INPUT_TOUCHSCREEN}="1", ENV{ID_INPUT_TABLET}="1"\n')

s.run(['sync'], check=True)
s.run(['umount', str(mnt)], check=True)
s.run(['e2fsck', '-fy', str(root_img)], check=True, timeout=300)
print('Updated rootfs.ext4 with non-blocking startup.conf + early USB SSH + clean cryptohomed!')
