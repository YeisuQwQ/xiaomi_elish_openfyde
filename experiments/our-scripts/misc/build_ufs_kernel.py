from pathlib import Path
import subprocess as s
import os, shutil, json

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
W_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')

# Backup all our custom-patched source files before calling restore_files()!
backups = {
    'traps.c': W/'arch/arm64/kernel/traps.c',
    'drm_gem.c': W/'drivers/gpu/drm/drm_gem.c',
    'drm_file.c': W/'drivers/gpu/drm/drm_file.c',
    'drm_self_refresh.c': W/'drivers/gpu/drm/drm_self_refresh_helper.c',
    'drm_connector.c': W/'drivers/gpu/drm/drm_connector.c',
    'reboot.c': W/'kernel/reboot.c',
    'seccomp.c': W/'kernel/seccomp.c',
    'init.c': W/'arch/arm64/mm/init.c',
}
backup_dir = Path('/tmp/ufs-patch-backup')
backup_dir.mkdir(parents=True, exist_ok=True)
for k, p in backups.items():
    if p.exists():
        shutil.copyfile(p, backup_dir/k)
        print('Backed up', k, p.stat().st_size)

# Check which of our key patches exist and ensure they stay in tree:
# Do NOT call restore_files() so we preserve traps.c (RCpc emulator), drm_file.c (FMODE fix), drm_connector.c (Normal orientation), reboot.c guard, seccomp.c, drm_gem.c, drm_self_refresh!
# Just verify our key strings exist in them:
checks = [
    (W/'arch/arm64/kernel/traps.c', 'try_emulate_rcpc'),
    (W/'drivers/gpu/drm/drm_file.c', 'FMODE_LSEEK'),
    (W/'drivers/gpu/drm/drm_gem.c', '0 && !drm_vma_node_is_allowed'),
    (W/'drivers/gpu/drm/drm_self_refresh_helper.c', 'drm_self_refresh_helper_entry_work'),
    (W/'drivers/gpu/drm/drm_connector.c', 'DRM_MODE_PANEL_ORIENTATION_NORMAL'),
]
for p, needle in checks:
    if p.exists():
        txt = p.read_text(errors='replace')
        print(f'check {p.name} has {needle!r}:', needle in txt)

# Enable UFS driver built-in
config_tool = W/'scripts/config'
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

s.run([str(config_tool), '--file', str(W/'.config'), '--enable', 'SCSI_UFSHCD', '--enable', 'SCSI_UFSHCD_PLATFORM', '--enable', 'SCSI_UFS_QCOM'], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
cfg = (W/'.config').read_text()
for l in cfg.splitlines():
    if 'SCSI_UFS' in l:
        print(l)

# Build kernel Image
with (W_out/'build-ufs.log').open('w') as log:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=log, stderr=s.STDOUT, timeout=3600)
print('Kernel build rc', r.returncode)
assert r.returncode == 0

img = (W/'arch/arm64/boot/Image').read_bytes()
dst_img = W_out/'Image-ufs-hardware'
dst_img.write_bytes(img)
print('Built UFS kernel Image:', dst_img, 'size=', len(img))
