from pathlib import Path
import subprocess as s
import os, hashlib, shutil, json, struct
import subprocess as sk

work = Path('/home/yeisu/disk-build-elish')
work.mkdir(parents=True, exist_ok=True)
root = work/'rootfs.ext4'
if root.exists():
    root.unlink()

s.run(['truncate', '-s', '4G', str(root)], check=True)
s.run(['mkfs.ext4', '-q', '-F', '-L', 'ROOTFS', str(root)], check=True, timeout=120)
s.run(['tune2fs', '-O', '^orphan_file', '-c', '-1', '-i', '0', str(root)], check=True, timeout=120)

src_root = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs')
m = Path('/home/yeisu/disk-build-elish/mnt')
m.mkdir(parents=True, exist_ok=True)
for _ in range(5):
    s.run(['umount', '-l', str(m)], capture_output=True)

r = s.run(['mount', '-o', 'rw,loop', str(root), str(m)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stderr

print('Copying clean rootfs...', flush=True)
s.run(['cp', '-a', str(src_root) + '/.', str(m) + '/'], check=True, timeout=900)
print('Copied.', flush=True)

# Ensure our kernel modules 7.3.0-elish-arm64+ are intact and have depmod index
mod_d = m/'lib/modules/7.3.0-elish-arm64+'
if mod_d.exists():
    print('Existing 7.3.0-elish-arm64+ modules dir found, running depmod...')
    s.run(['depmod', '-a', '-b', str(m), '7.3.0-elish-arm64+'], check=False, timeout=120)
    print('modules.dep bytes:', (mod_d/'modules.dep').stat().st_size if (mod_d/'modules.dep').exists() else 'missing')

# Mesa libs
mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
icd = json.loads((mb/'src/freedreno/vulkan/freedreno_icd.aarch64.json').read_text())
icd['ICD']['library_path'] = '/usr/lib64/libvulkan_freedreno.so'
(m/'usr/share/vulkan/icd.d').mkdir(parents=True, exist_ok=True)
(m/'usr/share/vulkan/icd.d/freedreno_icd.aarch64.json').write_text(json.dumps(icd) + '\n')

for rel_src, rel_dst in [
    ('src/gbm/libgbm.so.1.0.0', 'usr/lib64/libgbm.so.1.0.0'),
    ('src/gbm/backends/dri/dri_gbm.so', 'usr/lib64/gbm/dri_gbm.so'),
    ('src/gbm/backends/dri/dri_gbm.so', 'usr/local/lib/gbm/dri_gbm.so'),
    ('src/gallium/targets/dri/libgallium-25.0.7.so', 'usr/lib64/libgallium-25.0.7.so'),
    ('src/freedreno/vulkan/libvulkan_freedreno.so', 'usr/lib64/libvulkan_freedreno.so'),
    ('src/egl/libEGL.so.1.0.0', 'usr/lib64/libEGL.so.1.0.0'),
    ('src/mapi/es2api/libGLESv2.so.2.0.0', 'usr/lib64/libGLESv2.so.2.0.0'),
]:
    dst = m/rel_dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(mb/rel_src, dst)
    os.chmod(dst, 0o755)

for lib in ['libEGL.so.1', 'libEGL.so']:
    p = m/f'usr/lib64/{lib}'
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('libEGL.so.1.0.0')
for lib in ['libGLESv2.so.2', 'libGLESv2.so']:
    p = m/f'usr/lib64/{lib}'
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('libGLESv2.so.2.0.0')
for sl in ['libgbm.so', 'libgbm.so.1']:
    p = m/f'usr/lib64/{sl}'
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('libgbm.so.1.0.0')
(m/'usr/lib64/dri').mkdir(parents=True, exist_ok=True)
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    p = m/f'usr/lib64/dri/{dso}'
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('../libgallium-25.0.7.so')

# WiFi firmware (ath11k QCA6390)
fw_base = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/firmware/ath11k')
if fw_base.exists():
    shutil.copytree(fw_base, m/'usr/lib/firmware/ath11k', dirs_exist_ok=True)
    # Also link into /lib/firmware if separate directory
    (m/'lib/firmware').mkdir(parents=True, exist_ok=True)
    shutil.copytree(fw_base, m/'lib/firmware/ath11k', dirs_exist_ok=True)

# Touch bridge binary & job (starts BEFORE boot-services so bridge uinput device exists before Chrome opens /dev/input/*)
ts_src = Path('/mnt/e/AI2/tmp/ts_v41_saved.c').read_text()
Path('/tmp/ts_disk2.c').write_text(ts_src)
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ts_disk2.c', '-o', str(m/'usr/sbin/elish-ts-bridge')], check=True)
os.chmod(m/'usr/sbin/elish-ts-bridge', 0o755)
(m/'etc/init/elish-ts-bridge.conf').write_text(
    'description "Touchscreen compatibility bridge"\n'
    'start on starting boot-services\n'
    'respawn\n'
    'pre-start exec chmod 666 /dev/uinput\n'
    'exec /usr/sbin/elish-ts-bridge\n'
)

# WiFi module preload + MAC rule (runs before wpasupplicant and shill via udev and pre-startup)
(m/'etc/udev/rules.d').mkdir(parents=True, exist_ok=True)
(m/'etc/udev/rules.d/90-elish-wifi-mac.rules').write_text(
    'SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/sh -c \'ip link set dev %k down; ip link set dev %k address 02:11:22:33:44:55; ip link set dev %k up\'"\n'
)
(m/'etc/init/elish-load-modules.conf').write_text(
    'description "Load WiFi kernel modules early"\n'
    'start on starting pre-startup\n'
    'task\n'
    'script\n'
    '  /sbin/modprobe ath11k_pci 2>/dev/null || /usr/sbin/modprobe ath11k_pci 2>/dev/null || true\n'
    '  sleep 2\n'
    '  /bin/ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true\n'
    '  /bin/ip link set wlan0 up 2>/dev/null || true\n'
    'end script\n'
)

# Chrome flags
conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
(m/'etc/chrome_dev.conf').write_text(conf)

# Non-empty CHROME_COMMAND_FLAG avoids empty-arg parsing issue in session_manager
(m/'etc/init/ui.override').write_text('env CHROME_COMMAND_FLAG="--enable-logging=stderr"\n')

# Backlight max and kill frecon in ui-pre-start
ui_pre = m/'usr/share/cros/init/ui-pre-start'
t = ui_pre.read_text(errors='replace')
if 'elish-brightness' not in t:
    t = t.replace('#!/bin/sh\n', '#!/bin/sh\n# elish-brightness\necho 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true\n', 1)
    ui_pre.write_text(t)
os.chmod(ui_pre, 0o755)

# Root password (elish) + SSH key for maintenance
hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
sh_lines = (m/'etc/shadow').read_text().splitlines()
out_sh = []
for l in sh_lines:
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
(m/'etc/shadow').write_text('\n'.join(out_sh) + '\n')
os.chmod(m/'etc/shadow', 0o640)

pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
(m/'root/.ssh').mkdir(parents=True, exist_ok=True)
(m/'root/.ssh/authorized_keys').write_text(pub + '\n')
os.chmod(m/'root/.ssh', 0o700)
os.chmod(m/'root/.ssh/authorized_keys', 0o600)
(m/'etc/ssh/sshd_config.d').mkdir(parents=True, exist_ok=True)
(m/'etc/ssh/sshd_config.d/99-elish.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\n')
(m/'etc/sudoers.d').mkdir(parents=True, exist_ok=True)
(m/'etc/sudoers.d/99-elish-root').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')
os.chmod(m/'etc/sudoers.d/99-elish-root', 0o440)

# Stateful preparation: On physical 'linux' partition (PARTLABEL=linux), there is NO separate GPT 'STATE' partition.
# Prepare a real ext4 block device (loop image on rootfs, or directly bind /var to a real ext4 loop image) BEFORE chromeos_startup runs.
# Use real ext4 loop block device for /mnt/stateful_partition -> supports real fscrypt directory encryption for guest vault!
pre_setup_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >>/var/log/elish-pre-stateful.log 2>&1
echo "PRE-STATEFUL START"
mkdir -p /mnt/stateful_partition /var/log/ui /usr/local

STATEDEV=$(blkid -t PARTLABEL=STATE -o device 2>/dev/null | head -n 1)
if [ -z "$STATEDEV" ]; then
  IMG=/usr/local/stateful.ext4
  if [ ! -f "$IMG" ]; then
    dd if=/dev/zero of="$IMG" bs=1M count=1536 status=none
    mkfs.ext4 -F -q "$IMG" >/dev/null 2>&1 || true
  fi
  mount -o loop,noatime "$IMG" /mnt/stateful_partition 2>/dev/null || mount -o loop,noatime "$IMG" /mnt/stateful_partition
else
  mount -o rw,noatime "$STATEDEV" /mnt/stateful_partition 2>/dev/null || true
fi
echo "stateful mount: $(mount | grep stateful_partition)"
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
mkdir -p /var /home/chronos
# Only bind if not already mounted
if ! mount | grep -q " on /var "; then
  mount --bind /mnt/stateful_partition/var /var 2>/dev/null || true
fi
if ! mount | grep -q " on /home/chronos "; then
  mount --bind /mnt/stateful_partition/home /home/chronos 2>/dev/null || true
fi

ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
echo "PRE-STATEFUL END"
exit 0
'''
(m/'usr/local/elish-pre-stateful.sh').write_text(pre_setup_sh)
os.chmod(m/'usr/local/elish-pre-stateful.sh', 0o755)
(m/'etc/init/elish-pre-stateful.conf').write_text(
    'description "Prepare real ext4 stateful partition"\n'
    'start on stopped pre-startup\n'
    'task\n'
    'exec /usr/local/elish-pre-stateful.sh\n'
)

# startup.conf: runs after elish-pre-stateful (which triggers on stopped pre-startup, same event -> add dependency start on stopped elish-pre-stateful)
# Set startup start condition to `start on stopped elish-pre-stateful` so pre-stateful finishes mounting /var BEFORE chromeos_startup!
(m/'etc/init/startup.conf').write_text(
    'description "System startup script"\n'
    'oom score never\n'
    'start on stopped elish-pre-stateful\n'
    'exec chromeos_startup --verbosity=1 --no-encrypted-stateful\n'
)

# Disable clobber-state so it never wipes our stateful
(m/'sbin/clobber-state').write_text('#!/bin/sh\nexit 0\n')
os.chmod(m/'sbin/clobber-state', 0o755)

# Fix cryptohomed.conf start condition so it starts on started boot-services without waiting for TPM/chaps if TPM fails
cp = m/'etc/init/cryptohomed.conf'
ct = cp.read_text(errors='replace')
import re
ct = re.sub(r'start on started boot-services(?:\s*\\\s*and started [^\n]+)*', 'start on started boot-services', ct)
ct = ct.replace('stop on hwsec-stop-clients-signal\n', '')
# Also remove post-start gdbus wait block so cryptohomed doesn't block if name isn't claimed by root
ct = re.sub(r'post-start script.*?end script\n', '', ct, flags=re.S)
cp.write_text(ct)

# Prevent dbus post-stop reboot loops
dp = m/'etc/init/dbus.conf'
if dp.exists():
    dt = dp.read_text(errors='replace').replace('  reboot\n', '  /sbin/reboot\n')
    dp.write_text(dt)

# Ensure pre-startup triggers on boot: initramfs cmdline will pass init=/sbin/init, which is Upstart. Upstart emits 'startup' -> pre-startup runs (task) -> stopped pre-startup -> elish-pre-stateful -> stopped elish-pre-stateful -> startup -> boot-services -> dbus/wparsupplicant/shill -> ui!
# Wait: `pre-startup.conf` in FydeOS had `start on startup`, so when Upstart emits `startup` at init, `pre-startup` task runs and stops -> `stopped pre-startup` fires -> elish-pre-stateful runs -> `stopped elish-pre-stateful` fires -> `startup` (our job with different name? NO: both named startup!)
# CAUTION: naming two jobs 'startup' breaks! Name our job `elish-startup` (not 'startup')!
(m/'etc/init/startup.conf').unlink()  # remove original startup.conf so chromeos_startup runs from elish-startup.conf!
(m/'etc/init/elish-startup.conf').write_text(
    'description "FydeOS chromeos_startup on physical rootfs"\n'
    'oom score never\n'
    'start on stopped elish-pre-stateful\n'
    'exec chromeos_startup --verbosity=1 --no-encrypted-stateful\n'
)
# Ensure emit boot-services happens after chromeos_startup finishes! Add post-start or script wrapper to emit boot-services:
(m/'etc/init/elish-startup.conf').write_text(
    'description "FydeOS chromeos_startup on physical rootfs"\n'
    'oom score never\n'
    'start on stopped elish-pre-stateful\n'
    'task\n'
    'script\n'
    '  chromeos_startup --verbosity=1 --no-encrypted-stateful >/run/chromeos_startup.log 2>&1 || true\n'
    '  # Ensure stateful /var and /home/chronos are mounted if chromeos_startup skipped them\n'
    '  /usr/local/elish-post-cs.sh || true\n'
    '  initctl emit boot-services\n'
    'end script\n'
)

post_cs = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
if ! mount | grep -q " on /var "; then
  mount --bind /mnt/stateful_partition/var /var 2>/dev/null || true
fi
if ! mount | grep -q " on /home/chronos "; then
  mkdir -p /home/chronos /mnt/stateful_partition/home
  mount --bind /mnt/stateful_partition/home /home/chronos 2>/dev/null || true
fi
mkdir -p /var/log/ui /var/log/chrome /run/session_manager
exit 0
'''
(m/'usr/local/elish-post-cs.sh').write_text(post_cs)
os.chmod(m/'usr/local/elish-post-cs.sh', 0o755)

# Also ensure system-services starts when boot-services starts so shill/dbus/wparsupplicant/ui run (since startup wasn't standard, dbus & wpasupplicant start on started boot-services, shill on network-services, ui on boot-services + cgroups + lockbox-cache)
# Check if cgroups & lockbox-cache start on boot-services in FydeOS: cgroups.conf starts on started system-services or boot-services? Add a job that emits system-services once boot-services completes if needed? Better check cgroups.conf and lockbox-cache.conf:
for jn in ['cgroups.conf', 'lockbox-cache.conf', 'system-services.conf']:
    p = m/'etc/init'/jn
    if p.exists():
        print(f'=== {jn} start on ===')
        for l in p.read_text(errors='replace').splitlines():
            if l.startswith('start on') or l.startswith('exec') or l.startswith('task'):
                print('  ', l)

s.run(['sync'], check=True)
for _ in range(5):
    s.run(['umount', '-l', str(m)], capture_output=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)
print('rootfs clean & ready:', root.stat().st_size)

# Convert to Android sparse parts (each <= 512MB data blocks < 768MB max-download-size)
BLK = 4096
CHUNK_BLOCKS = 131072
part_bytes = []
cur_b = bytearray()
cur_chunks = 0
cur_blocks_in_part = 0

with root.open('rb') as f:
    while True:
        b = f.read(BLK)
        if not b:
            break
        if cur_blocks_in_part >= CHUNK_BLOCKS:
            hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
            part_bytes.append(hdr + bytes(cur_b))
            cur_b = bytearray()
            cur_chunks = 0
            cur_blocks_in_part = 0
        if b == b'\x00' * BLK:
            cur_b.extend(struct.pack('<HHII', 0xCAC2, 0, 1, 16) + b)
        else:
            cur_b.extend(struct.pack('<HHII', 0xCAC1, 0, 1, 12 + BLK) + b)
        cur_chunks += 1
        cur_blocks_in_part += 1

if cur_blocks_in_part > 0:
    hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
    part_bytes.append(hdr + bytes(cur_b))

out_dir = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install')
out_dir.mkdir(parents=True, exist_ok=True)
for old in out_dir.glob('sparse-*.img'):
    old.unlink()

print(f'Total sparse parts: {len(part_bytes)}')
for i, pb in enumerate(part_bytes):
    p = out_dir/f'sparse-{i+1}.img'
    p.write_bytes(pb)
    print(f'wrote {p.name}: {len(pb)} bytes, sha={hashlib.sha256(pb).hexdigest()[:16]}')
