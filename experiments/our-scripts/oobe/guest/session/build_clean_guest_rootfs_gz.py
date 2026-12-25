from pathlib import Path
import subprocess as s, os, gzip, hashlib, time

# Modify the clean base rootfs (instrumented-rootfs.img or disk-build-elish/rootfs.ext4 BEFORE our 7.3.8 edits -> use the known good RAM rootfs source!)
# Best source: use base instrumented-rootfs.img (untouched clean base) or fw-work/rootfs copy + known good settings from earlier v41 build!
# Actually we have /mnt/e/AI2/tmp/elish-r150-cable/disk-install/rootfs.raw (the 4GB image we already wrote & verified mountable, which has Mesa configs + elish-ts-bridge)!
# Better: use clean base `instrumented-rootfs.img` (which we know booted UI fine in 7.3.0) and apply only the proven working v41 Mesa + touch + ui configs, PLUS our new stateful space + single cryptohomed startup!

base = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-verbose-6k7w954_/instrumented-rootfs.img')
work = Path('/home/yeisu/ram-guest-clean')
work.mkdir(parents=True, exist_ok=True)
root = work/'rootfs.ext4'
if root.exists():
    root.unlink()
s.run(['cp', str(base), str(root)], check=True, timeout=300)
s.run(['tune2fs', '-O', '^orphan_file', str(root)], capture_output=True, check=False)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=300)

mnt = work/'mnt'
mnt.mkdir(parents=True, exist_ok=True)
s.run(['umount', '-l', str(mnt)], capture_output=True)
r = s.run(['mount', '-o', 'loop,rw', str(root), str(mnt)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr

import shutil
mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
usr64 = mnt/'usr/lib64'
for rel_src, rel_dst in [
    ('src/gbm/libgbm.so.1.0.0', 'usr/lib64/libgbm.so.1.0.0'),
    ('src/gbm/backends/dri/dri_gbm.so', 'usr/lib64/gbm/dri_gbm.so'),
    ('src/gbm/backends/dri/dri_gbm.so', 'usr/local/lib/gbm/dri_gbm.so'),
    ('src/gallium/targets/dri/libgallium-25.0.7.so', 'usr/lib64/libgallium-25.0.7.so'),
    ('src/egl/libEGL.so.1.0.0', 'usr/lib64/libEGL.so.1.0.0'),
    ('src/mapi/es2api/libGLESv2.so.2.0.0', 'usr/lib64/libGLESv2.so.2.0.0'),
]:
    dst = mnt/rel_dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    shutil.copyfile(mb/rel_src, dst)
    os.chmod(dst, 0o755)

for sl in ['libgbm.so', 'libgbm.so.1']:
    p = usr64/sl
    if p.exists() or p.is_symlink(): p.unlink()
    p.symlink_to('libgbm.so.1.0.0')
for sl, tgt in [('libEGL.so', 'libEGL.so.1.0.0'), ('libEGL.so.1', 'libEGL.so.1.0.0'), ('libGLESv2.so', 'libGLESv2.so.2.0.0'), ('libGLESv2.so.2', 'libGLESv2.so.2.0.0')]:
    p = usr64/sl
    if p.exists() or p.is_symlink(): p.unlink()
    p.symlink_to(tgt)

(mnt/'usr/lib64/dri').mkdir(parents=True, exist_ok=True)
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    p = usr64/f'dri/{dso}'
    if p.exists() or p.is_symlink(): p.unlink()
    p.symlink_to('../libgallium-25.0.7.so')

# Touch bridge binary (our latest static ts_v41)
ts_src = Path('/mnt/e/AI2/tmp/ts_v41_saved.c').read_text()
Path('/tmp/ts_clean_g.c').write_text(ts_src)
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ts_clean_g.c', '-o', str(mnt/'usr/sbin/elish-ts-bridge')], check=True)
os.chmod(mnt/'usr/sbin/elish-ts-bridge', 0o755)
(mnt/'etc/init/elish-ts-bridge.conf').write_text(
    'description "Touchscreen bridge"\n'
    'start on starting boot-services\n'
    'respawn\n'
    'pre-start exec chmod 666 /dev/uinput\n'
    'exec /usr/sbin/elish-ts-bridge\n'
)
(mnt/'etc/udev/rules.d').mkdir(parents=True, exist_ok=True)
(mnt/'etc/udev/rules.d/90-elis-ts-bridge.rules').write_text('SUBSYSTEM=="input", ATTRS{name}=="ElisTouchScreen", ENV{ID_INPUT_TOUCHSCREEN}="1"\n')

# Chrome flags
(mnt/'etc/chrome_dev.conf').write_text('\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api', '--remote-debugging-port=9229',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n')

# One single master Upstart task that sets up 2.5GB stateful + 2.5GB /home/.shadow + runs chromeos_startup ONCE + starts cryptohomed via Upstart ONCE + starts ui via Upstart with clean minijail (NO -i!)
# And stops elish-master41 interference by replacing/disabling old master jobs!
for old in ['elish-master41.conf', 'elish-chrome-debug.conf', 'elish-pre-desktop.conf', 'elish-ramos-master.conf', 'elish-stateful-lab.conf', 'elish-stateful-lab-watch.conf']:
    p = mnt/'etc/init'/old
    if p.exists():
        p.unlink()
        print('Removed old interfering job:', old)

# Clean stateful setup script (runs before boot-services / before ui)
w_clean_setup = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >/var/log/elish-clean-guest.log 2>&1
echo "CLEAN GUEST PREP START"

mkdir -p /var/lib/dbus /run/dbus /run/mojo /run/namespaces /run/session_manager /run/daemon-store /run/daemon-store-cache /home/.shadow /run/cryptohome/ephemeral_mount /var/log/ui
chmod 0711 /home/.shadow

# Mount 2.5GB ext4 over /home/.shadow and 3.0GB ext4 over /mnt/stateful_partition BEFORE cryptohomed starts so cryptohomed never sees low disk space!
if [ ! -f /tmp/shadow_ext4.img ]; then
  dd if=/dev/zero of=/tmp/shadow_ext4.img bs=1M count=2400 status=none
  mkfs.ext4 -q -F /tmp/shadow_ext4.img
  mount -o loop /tmp/shadow_ext4.img /home/.shadow
  mkdir -p /home/.shadow/daemon_store /home/user /home/root
  chmod 0711 /home/.shadow
fi
if ! mount | grep -q "/mnt/stateful_partition type ext4"; then
  dd if=/dev/zero of=/tmp/state_ext4.img bs=1M count=3000 status=none
  mkfs.ext4 -q -F /tmp/state_ext4.img
  # Overmount over existing /mnt/stateful_partition (android containers inside are unused in guest mode)
  mount -o loop /tmp/state_ext4.img /mnt/stateful_partition 2>/dev/null || true
  mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
  chown chronos:chronos /mnt/stateful_partition 2>/dev/null || true
  chmod 0711 /mnt/stateful_partition
fi
df -h /home/.shadow /mnt/stateful_partition

# Bind /var/lib/shill and /run/wpa_supplicant ownership
chown shill:shill /var/lib/shill 2>/dev/null || true
chown wpa:wpa /run/wpa_supplicant 2>/dev/null || true

# Start dbus via native Upstart
initctl start dbus 2>&1 || true
sleep 3

# Start mojo_service_manager directly (avoid Upstart job failing due to missing minijail permissions)
if ! ps -eo comm | grep -q "mojo_service_ma"; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_g.log 2>&1 </dev/null &
fi
sleep 2

# WiFi MAC set BEFORE wpasupplicant & shill start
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

# Start wpasupplicant and shill via native Upstart jobs (proper D-Bus permissions)
initctl start wpasupplicant 2>&1 || true
sleep 2
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
initctl start network-services 2>&1 || true
initctl start shill 2>&1 || true
sleep 2

# Protect USB RNDIS IP (never touch shill!)
(
  while true; do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    sleep 2
  done
) >/dev/null 2>&1 &

# Run chromeos_startup once to create /run/chromeos-config (timeout 12s, kernel noreboot guard active)
timeout 12 chromeos_startup --verbosity=1 --encrypted_stateful >/tmp/cs_g.log 2>&1 || true

# Ensure mnt_chrome is plain writable file NOT bind-mounted; session_manager (WITHOUT minijail -i) will create its own namespace and bind it to /run/namespaces/mnt_chrome in the SHARED mount namespace so cryptohomed (also in shared namespace!) can enter it!
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Ensure dbus and mojo still running after chromeos_startup
if ! pgrep -x dbus-daemon >/dev/null 2>&1; then
  initctl start dbus 2>&1 || true
  sleep 2
fi
if ! ps -eo comm | grep -q "mojo_service_ma"; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_g2.log 2>&1 </dev/null &
fi

# Start powerd & cryptohomed ONCE via native Upstart (single clean instances!)
initctl start powerd 2>&1 || true
initctl start cryptohomed 2>&1 || true
sleep 5
initctl status cryptohomed

# Start touch bridge via Upstart & reload udev
initctl start elish-ts-bridge 2>&1 || true
sleep 2
udevadm control --reload-rules 2>/dev/null || true

# Start ui via clean ui.conf (no -i on minijail so mnt_chrome mount by session_manager is visible to cryptohomed!)
pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 10

# Keep brightness at max forever
while true; do
  echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
  sleep 2
done
'''
(mnt/'usr/local/elish-clean-guest.sh').parent.mkdir(parents=True, exist_ok=True)
(mnt/'usr/local/elish-clean-guest.sh').write_text(w_clean_setup)
os.chmod(mnt/'usr/local/elish-clean-guest.sh', 0o755)

(mnt/'etc/init/elish-clean-guest.conf').write_text(
    'description "Clean Guest Bringup"\n'
    'start on starting boot-services\n'
    'respawn\n'
    'respawn limit 3 30\n'
    'exec /usr/local/elish-clean-guest.sh\n'
)

# Clean ui.conf with NO -i and NO empty CHROME_COMMAND_FLAG and NO tmpfiles EPERM
(mnt/'etc/init/ui.conf').write_text('''description "User Interface"
start on manual-start-ui-clean
stop on starting pre-shutdown
respawn
respawn limit 5 15
oom score never

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui
env LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"

exec minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- \\
  /sbin/session_manager \\
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
''')

# ui-pre-start exits 0
(mnt/'usr/share/cros/init/ui-pre-start').write_text('''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /var/log/ui /run/session_manager
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
exit 0
''')
os.chmod(mnt/'usr/share/cros/init/ui-pre-start', 0o755)

# Root password & sshd
import subprocess as sk
hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
lines = (mnt/'etc/shadow').read_text().splitlines()
out = []
for l in lines:
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out.append(l)
(mnt/'etc/shadow').write_text('\n'.join(out) + '\n')
os.chmod(mnt/'etc/shadow', 0o640)

pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
(mnt/'root/.ssh').mkdir(parents=True, exist_ok=True)
(mnt/'root/.ssh/authorized_keys').write_text(pub + '\n')
os.chmod(mnt/'root/.ssh', 0o700)
os.chmod(mnt/'root/.ssh/authorized_keys', 0o600)

# Disable clobber-state
(mnt/'sbin/clobber-state').write_text('#!/bin/sh\nexit 0\n')
os.chmod(mnt/'sbin/clobber-state', 0o755)

# Keep native dbus.conf/wparsupplicant/shill from starting before master sets MAC: modify their start on to manual (master starts them via initctl)
import re
for fn in ['dbus.conf', 'wpasupplicant.conf', 'shill.conf']:
    p = mnt/'etc/init'/fn
    if p.exists():
        t = p.read_text(errors='replace')
        t = re.sub(r'^start on .*$', 'start on manual-only-clean', t, flags=re.M)
        # Remove multi-line and conditions on start on
        lines_out = []
        skipping = False
        for l in t.splitlines():
            if l.startswith('start on'):
                lines_out.append('start on manual-only-clean')
                skipping = True
                continue
            if skipping:
                if l.strip().startswith('\\') or l.strip().startswith('and ') or l.strip() == 'and':
                    continue
                skipping = False
            lines_out.append(l)
        p.write_text('\n'.join(lines_out) + '\n')

# cryptohomed: manual only + remove post-start block + remove TPM dependency lines so initctl start cryptohomed runs single instance cleanly!
p = mnt/'etc/init/cryptohomed.conf'
t = p.read_text(errors='replace')
lines_out = []
skipping = False
in_post = False
for l in t.splitlines():
    if l.startswith('post-start script'):
        in_post = True
        continue
    if in_post:
        if l.strip() == 'end script':
            in_post = False
        continue
    if l.startswith('start on'):
        lines_out.append('start on manual-cryptohome-only')
        skipping = True
        continue
    if skipping:
        if l.strip().startswith('\\') or l.strip().startswith('and ') or l.strip() == 'and':
            continue
        skipping = False
    lines_out.append(l)
(mnt/'etc/init/cryptohomed.conf').write_text('\n'.join(lines_out) + '\n')
print('Cleaned cryptohomed.conf')

s.run(['sync'], check=True)
s.run(['umount', str(mnt)], check=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=300)

# Build 3GB GPT raw image (p1=256MB state, p36=2.75GB rootfs) matching previous ram-fydeos-gpt.raw layout:
# Original ram-fydeos-gpt.raw had p1 at sector 2048..526335 (256MB), p36 at sector 528384..6170623 (2.75GB). Keep exact GPT layout from existing ram-fydeos-gpt.raw!
orig_disk = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/ram-fydeos-gpt.raw')
new_disk = work/'ram-fydeos-gpt.raw'
# Read only first 1MB GPT header + last 1MB backup GPT? Simpler: copy first 2MB and last 2MB? Original disk is 2.9GB sparse -> copy whole sparse file via seek! Use cp --sparse=always
s.run(['cp', '--sparse=always', str(orig_disk), str(new_disk)], check=True, timeout=300)
# Write rootfs into sector 528384 (offset = 528384*512 = 270532608)
s.run(['dd', f'if={root}', f'of={new_disk}', 'bs=512', 'seek=528384', 'conv=notrunc,sparse'], check=True, timeout=600)
s.run(['sync'], check=True)

# Compress to E: drive gz atomically
out_gz = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/serve-update.gz')
if out_gz.exists(): out_gz.unlink()
t0 = time.time()
with out_gz.open('wb') as out_f:
    with gzip.GzipFile(filename='', mode='wb', fileobj=out_f, compresslevel=3, mtime=0) as g:
        with new_disk.open('rb') as fin:
            while True:
                b = fin.read(16*1024*1024)
                if not b: break
                g.write(b)
# Verify gz integrity
h = hashlib.sha256()
with gzip.open(out_gz, 'rb') as gf:
    while True:
        b = gf.read(16*1024*1024)
        if not b: break
        h.update(b)
expected_h = hashlib.sha256(new_disk.read_bytes()).hexdigest()
assert h.hexdigest() == expected_h, 'SHA mismatch!'
out_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print(f'CLEAN GUEST RAM IMAGE GZ READY & VERIFIED in {time.time()-t0:.1f}s, size={out_gz.stat().st_size}')
