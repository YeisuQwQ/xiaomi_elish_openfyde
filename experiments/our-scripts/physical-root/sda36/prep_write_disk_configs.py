from pathlib import Path
import subprocess as s

# Create a small tar archive containing all config files we want to unpack into physical rootfs /dev/sda36
stage = Path('/tmp/disk_overlays_738')
if stage.exists():
    import shutil
    shutil.rmtree(stage)
stage.mkdir(parents=True)

def w(rel, txt, mode=0o755):
    p = stage/rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt)
    p.chmod(mode)

# 1. Copy static RNDIS binary into /usr/local/sbin/elish-rndis-up
import shutil
(stage/'usr/local/sbin').mkdir(parents=True, exist_ok=True)
shutil.copyfile('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/elish-rndis-up', stage/'usr/local/sbin/elish-rndis-up')
(stage/'usr/local/sbin/elish-rndis-up').chmod(0o755)

# 2. Early WiFi modules loader Upstart job (runs BEFORE shill/wpasupplicant starts, i.e. at starting pre-startup)
w('etc/init/elish-wifi-modules.conf', '''description "Load WiFi modules early and set MAC"
start on starting pre-startup
task
script
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  /sbin/modprobe ath11k 2>/dev/null || true
  /sbin/modprobe ath11k_pci 2>/dev/null || true
  sleep 3
  for i in 1 2 3 4 5 6 7 8 9 10; do
    mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
    if [ -n "$mac" ] && [ "$mac" != "00:00:00:00:00:00" ]; then break; fi
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    sleep 1
  done
  ip link set wlan0 up 2>/dev/null || true
end script
''', 0o644)

# 3. USB RNDIS recovery + SSH daemon job (starts on started boot-services so SSH is reachable regardless of desktop state)
w('etc/init/elish-usbnet.conf', '''description "Elish USB RNDIS recovery and SSH keepalive"
start on started boot-services
respawn
respawn limit 5 30

exec /bin/sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  /usr/local/sbin/elish-rndis-up || true
  mkdir -p /run/sshd
  chmod 0755 /run/sshd
  # Generate host keys if missing
  if [ ! -f /etc/ssh/ssh_host_ed25519_key ]; then
    ssh-keygen -A 2>/dev/null || true
  fi
  /usr/sbin/sshd -p 22 2>/dev/null || true
  while true; do
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    sleep 2
  done
'
''', 0o644)

# 4. Clean chrome_dev.conf
w('etc/chrome_dev.conf', '''!--use-gl
!--use-angle
!--disable-gpu-compositing
--use-gl=angle
--use-angle=gl-egl
--ignore-gpu-blocklist
--no-sandbox
--disable-gpu-sandbox
--disable-seccomp-filter-sandbox
--use-first-display-as-internal
--touch-events=enabled
--enable-oobe-test-api
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
''', 0o644)

# 5. Clean ui.conf: NO empty CHROME_COMMAND_FLAG, NO tmpfiles EPERM, NO blocking post-start, includes LSB_RELEASE!
# Note: session_manager needs Upstart to emit the right env so /run/namespaces/mnt_chrome is created BY session_manager (which unshares CLONE_NEWNS and bind-mounts /proc/self/ns/mnt!).
# In Upstart job we must NOT bind mnt_chrome to nsfs, and we must ensure /run/namespaces is a directory and mnt_chrome does NOT exist as stale file (tmpfiles C stanza creates it).
w('etc/init/ui.conf', '''description "User Interface"
start on started boot-services and stopped cgroups and started lockbox-cache
stop on starting pre-shutdown
oom score -100
limit nice 40 40
limit rtprio 10 10
kill timeout 20
expect fork

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui
env LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"
env CHROME_COMMAND_FLAG="--enable-logging=stderr"

pre-start exec /usr/share/cros/init/ui-pre-start

exec minijail0 -i --no-default-runtime-environment \\
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \\
  /sbin/session_manager \\
  "${CHROME_COMMAND_FLAG}"
''', 0o644)
# Also make sure post-start cgroups block from original ui.conf is NOT included (it's omitted cleanly, session_manager still starts!).

# Clean powerd.conf so powerd runs and NEVER suspends: disable_suspend via kernel CMDLINE or pref; kernel already has CONFIG_SUSPEND=n so suspend is IMPOSSIBLE!
# Keep original powerd.conf (it starts on started boot-services). Brightness loop in elish-usbnet keeps backlight at 2047.

# Touch bridge: also keep uinput bridge as fallback (if native NVT touch lacks BTN_TOUCH single touch, bridge helps; but bridge GRABS NVTCapacitiveTouchScreen which NVT native driver already emits proper ABS_X? Check: earlier NVT lacked ABS_X so bridge was needed! Keep bridge via Upstart job before boot-services completes)
w('etc/init/elish-ts-bridge.conf', '''description "Touchscreen bridge"
start on starting boot-services
respawn
pre-start exec chmod 666 /dev/uinput
exec /usr/sbin/elish-ts-bridge
''', 0o644)

# Pack into tar.gz on E: drive
import tarfile
tar_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/overlay-configs.tar.gz')
with tarfile.open(tar_out, 'w:gz') as tf:
    for p in stage.rglob('*'):
        rel = str(p.relative_to(stage))
        info = tarfile.TarInfo(rel)
        info.mode = p.stat().st_mode & 0o777
        if p.is_file():
            data = p.read_bytes()
            info.size = len(data)
            import io
            tf.addfile(info, io.BytesIO(data))
print('Packed overlay-configs.tar.gz size:', tar_out.stat().st_size)
