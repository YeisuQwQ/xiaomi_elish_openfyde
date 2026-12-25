from pathlib import Path
import subprocess as s
import os, hashlib, shutil, json
import subprocess as sk

work = Path('/tmp/disk-build-v1')
work.mkdir(parents=True, exist_ok=True)
root = work/'rootfs.ext4'
if root.exists():
    root.unlink()

s.run(['truncate', '-s', '4G', str(root)], check=True)
s.run(['mkfs.ext4', '-q', '-F', '-L', 'ROOTFS', str(root)], check=True, timeout=120)
s.run(['tune2fs', '-O', '^orphan_file', '-c', '-1', '-i', '0', str(root)], check=True, timeout=120)

src_root = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs')
m = Path('/tmp/disk-rootfs-mnt')
m.mkdir(parents=True, exist_ok=True)
for _ in range(5):
    s.run(['umount', '-l', str(m)], capture_output=True)

r = s.run(['mount', '-o', 'rw,loop', str(root), str(m)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stderr

print('Copying clean rootfs...', flush=True)
s.run(['cp', '-a', str(src_root) + '/.', str(m) + '/'], check=True, timeout=900)
print('Copied.', flush=True)

# Install our hardware kernel modules (7.3.0-elish-arm64+)
# Find where build script outputs modules
r_m = s.run(['find', '/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw', '/tmp', '/home/yeisu/chromaos-port/platform2-build-r150/native-d-build', '-maxdepth', '6', '-type', 'd', '-name', '7.3.0-elish-arm64*', '-path', '*modules*'], capture_output=True, text=True)
print('Kernel module dirs found:', r_m.stdout)
mod_dirs = [x for x in r_m.stdout.splitlines() if '/kernel' not in x or True]
# Also check standard kernel build tree path
kbuild = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
if (kbuild/'lib/modules').exists():
    for sub in (kbuild/'lib/modules').iterdir():
        dst = m/'usr/lib/modules'/sub.name
        if dst.exists():
            s.run(['cp', '-a', str(sub) + '/.', str(dst) + '/'], check=False)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            s.run(['cp', '-a', str(sub), str(dst)], check=True)
        # Also ensure /lib/modules symlink points to usr/lib/modules
print('Modules in rootfs:', [p.name for p in (m/'usr/lib/modules').iterdir()] if (m/'usr/lib/modules').exists() else 'none')
print('Modules in /lib/modules:', [p.name for p in (m/'lib/modules').iterdir()] if (m/'lib/modules').exists() else 'none')

# Install Mesa libs (0x5505 fixed)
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

# Install ath11k wifi firmware & regulatory.db from rootfs existing or host firmware dirs
# Check where ath11k firmware already is:
for base_fw in [Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/firmware'), Path('/usr/lib/firmware')]:
    if (base_fw/'ath11k/QCA6390').exists():
        dst_fw = m/'usr/lib/firmware/ath11k'
        dst_fw.parent.mkdir(parents=True, exist_ok=True)
        s.run(['cp', '-a', str(base_fw/'ath11k'), str(m/'usr/lib/firmware/')], check=False)
        print('Copied ath11k firmware from', base_fw)
        break
# Also copy any ath11k files found elsewhere into /lib/firmware and /usr/lib/firmware
r_fw = s.run(['find', '/home/yeisu/chromaos-port', '/usr/lib/firmware', '/lib/firmware', '-maxdepth', '5', '-name', 'amss20.bin', '-o', '-name', 'mbn.bin', '-o', '-name', 'board-2.bin', '-path', '*QCA6390*'], capture_output=True, text=True)
print('Found ath11k fw files:', r_fw.stdout[:500])

# Install Touch Bridge (auto-start before UI)
ts_src = Path('/mnt/e/AI2/tmp/ts_v41_saved.c').read_text()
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

# WiFi MAC udev rule (sets MAC immediately when wlan0 is added by udev, BEFORE shill/wpasupplicant start!)
(m/'etc/udev/rules.d').mkdir(parents=True, exist_ok=True)
(m/'etc/udev/rules.d/90-elish-wifi-mac.rules').write_text(
    'SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/sh -c \'ip link set dev %k down; ip link set dev %k address 02:11:22:33:44:55; ip link set dev %k up\'"\n'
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

# ui.override: FydeOS uses non-empty CHROME_COMMAND_FLAG which avoids empty arg; add our GL flags via chrome_dev.conf, keep CHROME_COMMAND_FLAG clean and non-empty:
(m/'etc/init/ui.override').write_text('env CHROME_COMMAND_FLAG="--enable-logging=stderr"\n')

# Backlight brightness & pre-start frecon guard in ui-pre-start
ui_pre = m/'usr/share/cros/init/ui-pre-start'
t = ui_pre.read_text(errors='replace')
if 'elish-brightness' not in t:
    t = t.replace('#!/bin/sh\n', '#!/bin/sh\n# elish-brightness\npkill -9 frecon 2>/dev/null || true\necho 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true\n', 1)
    ui_pre.write_text(t)
os.chmod(ui_pre, 0o755)

# Ensure /sbin/reboot protection: only reboot to bootloader when 'bootloader' argument, otherwise normal reboot is fine on disk install! Keep original reboot on disk install (physical disk install doesn't need reboot blocker, system is on real disk!).
# Restore original reboot from fw-work/rootfs if present:
if (src_root/'sbin/reboot').exists():
    shutil.copy2(src_root/'sbin/reboot', m/'sbin/reboot')

# Root SSH access (pass elish + pubkey) so user has root shell for maintenance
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

# Important for ChromeOS on non-ChromeOS GPT: startup script runs `chromeos_startup --encrypted_stateful` which looks for PARTLABEL=STATE.
# Check how /mnt/stateful_partition gets mounted when there is no p1 STATE partition:
# In chromeos_startup, `--no-encrypted-stateful` mounts ext4 stateful at PARTLABEL=STATE? Let's check startup.conf & stateful_mount logic:
# If we create /mnt/stateful_partition on rootfs as ext4 directory OR bind a loop ext4, cryptohome needs /mnt/stateful_partition on ext4.
# Simplest native way: pass `--no-encrypted-stateful` to chromeos_startup? Let's test or check strings!
# Let's check stateful_mount.cc logic via strings near "noencrypted_stateful" / "rootdev does not have stateful partition":
b_cs = (m/'sbin/chromeos_startup').read_bytes()
import re
for st in re.findall(rb'[ -~]{8,100}\x00', b_cs):
    s_st = st[:-1].decode()
    if any(k in s_st for k in ('stateful', 'encstateful', 'no-encrypted', 'PARTLABEL', 'rootdev', '/dev/')) and len(s_st) < 90:
        print('CS_STR:', s_st)

# Create a pre-startup Upstart job (runs BEFORE startup job!) that:
# 1) sets up /mnt/stateful_partition on an ext4 loop image inside rootfs (/usr/local/share/.stateful.ext4) if no physical STATE partition exists
#    Mounting a real ext4 block device via loop gives real ext4 fscrypt support for cryptohome guest vaults!
# 2) creates wifi MAC, creates /var and /home/chronos/user directories on stateful ext4 and mounts --bind /dev/.var and /dev/.home!
# Actually ChromeOS startup itself mounts /var and /home/chronos from stateful partition. If /mnt/stateful_partition is mounted from a real ext4 loop image BEFORE `startup` runs, chromeos_startup detects stateful already mounted and just mounts /var and /home/chronos on it!

pre_setup_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /mnt/stateful_partition /var/log/ui
# If PARTLABEL=STATE block device exists, mount it; otherwise create/reuse a 1.5GB ext4 loop image on rootfs
STATEDEV=$(blkid -t PARTLABEL=STATE -o device 2>/dev/null | head -n 1)
if [ -z "$STATEDEV" ]; then
  IMG=/usr/local/stateful.ext4
  mkdir -p /usr/local
  if [ ! -f "$IMG" ]; then
    dd if=/dev/zero of="$IMG" bs=1M count=1536 status=none 2>/dev/null || dd if=/dev/zero of="$IMG" bs=1M count=1024
    mkfs.ext4 -F -q "$IMG" >/dev/null 2>&1 || true
  fi
  mount -o loop,noatime "$IMG" /mnt/stateful_partition 2>/dev/null || true
else
  mount -o rw,noatime "$STATEDEV" /mnt/stateful_partition 2>/dev/null || true
fi
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
mount --bind /mnt/stateful_partition/var /var 2>/dev/null || true
mkdir -p /home/chronos
mount --bind /mnt/stateful_partition/home /home/chronos 2>/dev/null || true
# WiFi MAC early
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
exit 0
'''
Path(m/'usr/local').mkdir(parents=True, exist_ok=True)
(m/'usr/local/elish-pre-stateful.sh').write_text(pre_setup_sh)
os.chmod(m/'usr/local/elish-pre-stateful.sh', 0o755)
(m/'etc/init/elish-pre-stateful.conf').write_text(
    'description "Prepare real ext4 stateful partition"\n'
    'start on starting pre-startup\n'
    'task\n'
    'exec /usr/local/elish-pre-stateful.sh\n'
)

# Keep original startup.conf but make chromeos_startup use --no-encrypted-stateful? Keep --encrypted_stateful? With /mnt/stateful_partition already mounted from ext4 loop, pass --no-encrypted-stateful to avoid dm-crypt dependency on TPM!
# Check if --no-encrypted-stateful is supported: we saw string "--no-encrypted-stateful disable encrypted stateful" in binary -> YES supported!
(m/'etc/init/startup.conf').write_text(
    'description "System startup script"\n'
    'oom score never\n'
    'start on stopped pre-startup\n'
    'exec chromeos_startup --verbosity=1 --no-encrypted-stateful\n'
)

# Disable clobber-state (wipes stateful!) with noop so it never wipes our disk state
(m/'sbin/clobber-state').write_text('#!/bin/sh\nexit 0\n')
os.chmod(m/'sbin/clobber-state', 0o755)

# Fix cryptohome start condition so it doesn't hang forever waiting for tpm_managerd/chapsd if TPM daemons fail on this kernel:
cp = m/'etc/init/cryptohomed.conf'
ct = cp.read_text(errors='replace')
ct = ct.replace('start on started boot-services \\\n      and started tpm_managerd \\\n      and started chapsd \\\n      and started device_managementd', 'start on started boot-services')
(m/'etc/init/cryptohomed.conf').write_text(ct)

# Remove dbus post-stop 'reboot' to prevent boot loops
dp = m/'etc/init/dbus.conf'
if dp.exists():
    dt = dp.read_text(errors='replace').replace('  reboot\n', '  /sbin/reboot -f bootloader\n') # if dbus really crashes on disk, rebooting to bootloader is safe (no boot loop into internal OS)
    dp.write_text(dt)

# Create /dev/loop devices & losetup binaries present?
print('losetup exists:', (m/'sbin/losetup').exists() or (m/'usr/sbin/losetup').exists(), 'mkfs.ext4 exists:', (m/'sbin/mkfs.ext4').exists() or (m/'usr/sbin/mkfs.ext4').exists())

s.run(['sync'], check=True)
s.run(['umount', str(m)], check=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)
print('rootfs.ext4 built & clean:', root, root.stat().st_size)
