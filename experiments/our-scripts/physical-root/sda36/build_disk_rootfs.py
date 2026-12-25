from pathlib import Path
import subprocess as s
import os, hashlib, shutil, json
import subprocess as sk

# Build a dedicated native-on-disk rootfs.ext4 (4GB size initially, expands to 6.6GB on first boot)
out_dir = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install')
out_dir.mkdir(parents=True, exist_ok=True)
root = out_dir/'rootfs.ext4'
if root.exists():
    root.unlink()

# Create 4GB sparse file then populate by copying from fw-work/rootfs (clean physical-partition rootfs with official scripts)
s.run(['truncate', '-s', '4G', str(root)], check=True)
s.run(['mkfs.ext4', '-F', '-L', 'ROOTFS', '-U', 'clear', str(root)], check=True, capture_output=True)
# Use random UUID to avoid collision, tune2fs without quota features that confuse chromeos_startup
r_uuid = s.run(['uuidgen'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['tune2fs', '-U', r_uuid, '-O', '^orphan_file', '-c', '-1', '-i', '0', str(root)], check=True, timeout=120)

src_root = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs')
m = Path('/tmp/disk-rootfs-mnt')
m.mkdir(parents=True, exist_ok=True)
for _ in range(5):
    s.run(['umount', '-l', str(m)], capture_output=True)

r = s.run(['mount', '-o', 'rw,loop', str(root), str(m)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stderr

print('Copying clean physical rootfs from fw-work/rootfs via cp -a (preserving symlinks/owners/xattrs)...', flush=True)
s.run(['cp', '-a', str(src_root) + '/.', str(m) + '/'], check=True, timeout=900)
print('Copy complete.', flush=True)

# Install kernel modules from our hardware kernel build so all needed modules (wifi, etc.) match kernel version!
hw_rel = '7.3.0-elish-arm64+'
mod_src = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src/modules/lib/modules')
r_ls = s.run(['find', '/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src', '-maxdepth', '4', '-name', hw_rel, '-type', 'd'], capture_output=True, text=True)
print('module dirs found:', r_ls.stdout)
mods_candidates = list(Path('/home/yeisu/chromaos-port').glob(f'**/lib/modules/{hw_rel}'))
print('hw_rel module dirs:', mods_candidates[:5])
for cand in mods_candidates[:2]:
    if (cand/'kernel').exists() or (cand/'modules.dep').exists():
        dst_mod = m/f'lib/modules/{hw_rel}'
        dst_mod.parent.mkdir(parents=True, exist_ok=True)
        s.run(['cp', '-a', str(cand), str(dst_mod)], check=False)
        break

# Check /lib/modules already in fw-work/rootfs
for p in (m/'lib/modules').glob('*') if (m/'lib/modules').exists() else []:
    print('existing modules dir in rootfs:', p.name)
for p in (m/'usr/lib/modules').glob('*') if (m/'usr/lib/modules').exists() else []:
    print('existing usr/lib/modules dir:', p.name)

# Install our fixed Mesa GBM (0x5505 + has_dmabuf_import) and Gallium and libEGL/GLESv2
mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
vkdir = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/vk-loader-arm64/x/usr/lib/aarch64-linux-gnu')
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
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('libEGL.so.1.0.0')
for lib in ['libGLESv2.so.2', 'libGLESv2.so']:
    p = m/f'usr/lib64/{lib}'
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('libGLESv2.so.2.0.0')
for sl in ['libgbm.so', 'libgbm.so.1']:
    p = m/f'usr/lib64/{sl}'
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('libgbm.so.1.0.0')
(m/'usr/lib64/dri').mkdir(parents=True, exist_ok=True)
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    p = m/f'usr/lib64/dri/{dso}'
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('../libgallium-25.0.7.so')

# Install WiFi firmware (ath11k QCA6390) & regulatory.db if available in xiaomi-elish-linux firmware or in rootfs
# Check ath11k fw on host
fw_candidates = [
    '/home/yeisu/chromaos-port/xiaomi-elish-linux/firmware/ath11k',
    '/usr/lib/firmware/ath11k',
]
for fw in fw_candidates:
    p = Path(fw)
    if p.exists():
        print('Found wifi fw dir:', p)
        s.run(['cp', '-a', str(p), str(m/'usr/lib/firmware/')], check=False)

# Find ath11k firmware in build/fw-work or previous ram rootfs via debugfs? Check /lib/firmware in fw-work rootfs:
ath_in_rootfs = list(m.glob('**/ath11k/QCA6390/**/*'))
print('ath11k fw already in rootfs count:', len(ath_in_rootfs))
for p in ath_in_rootfs[:10]:
    print('  fw:', p)

# Install touch bridge static binary & Upstart job (must run BEFORE ui starts so Chrome sees ElisTouchScreen on startup)
# Modify touch bridge so it waits until udev is up and starts early (start on started udev-boot or started boot-services, and pre-start in ui kills frecon? No, bridge must be up before session_manager opens input devices -> start on starting boot-services and run with respawn)
ts_src = Path('/mnt/e/AI2/tmp/ts_v41_saved.c').read_text()
# Make touch bridge NOT depend on sleep loop for udev trigger so it exits? Keep running to forward events. Start on starting boot-services with respawn; also set udev rule right at boot before UI.
Path('/tmp/ts_disk.c').write_text(ts_src)
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ts_disk.c', '-o', str(m/'usr/sbin/elish-ts-bridge')], check=True)
os.chmod(m/'usr/sbin/elish-ts-bridge', 0o755)
(m/'etc/init/elish-ts-bridge.conf').write_text(
    'description "Touchscreen compatibility bridge"\n'
    'start on starting boot-services\n'
    'respawn\n'
    'pre-start exec chmod 666 /dev/uinput\n'
    'exec /usr/sbin/elish-ts-bridge\n'
)

# WiFi MAC udev rule (sets MAC immediately when wlan0 is added by udev, BEFORE shill/wparsupplicant start!)
(m/'etc/udev/rules.d').mkdir(parents=True, exist_ok=True)
(m/'etc/udev/rules.d/90-elish-wifi-mac.rules').write_text(
    'SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/sh -c \'ip link set dev %k down; ip link set dev %k address 02:11:22:33:44:55; ip link set dev %k up\'"\n'
)

# chrome_dev.conf for physical install:
# Clean Mesa GL flags + touch + first display internal + remote debug on localhost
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

# CRITICAL FIX FOR PHYSICAL STARTUP:
# In FydeOS startup.conf, `exec chromeos_startup --verbosity=1 --encrypted_stateful` requires stateful partition p1 (PARTLABEL=STATE).
# On physical disk 'linux' partition (PARTLABEL=linux), there is NO separate p1 state partition inside that partition (GPT has only one 'linux' partition)!
# How does official FydeOS install on 'linux' handle stateful?
# On official FydeOS elish flash: GPT on 'linux' partition? No, official FydeOS uses ChromeOS partition layout: STATE (p1) inside... Wait: `linux` partition 6.6GB holds rootfs, and where is /mnt/stateful_partition?
# Let's check chromeos_startup behavior without --encrypted_stateful: it mounts unencrypted stateful on a separate stateful partition OR tmpfs.
# Safer & proven working on physical disk: mount an ext4 image file for stateful? NO, ChromeOS stateful mount helper checks root device!
# Check how fw-work/rootfs/etc/init/startup.conf or /etc/fstab sets up /var and /mnt/stateful_partition!
fstab = m/'etc/fstab'
print('=== fw-work /etc/fstab ===')
print(fstab.read_text(errors='replace') if fstab.exists() else 'no fstab')

s.run(['sync'], check=True)
s.run(['umount', str(m)], check=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)
print('Intermediate rootfs written (need fstab/stateful check before finalizing)', flush=True)
