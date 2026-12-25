from pathlib import Path
import subprocess as sp, os, shutil, tarfile, difflib

REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')
work = Path('/tmp/standard-tar-build-738')
if work.exists():
    shutil.rmtree(work)
work.mkdir()

# Use real GNU tar (preserves symlinks properly)
sp.run(['tar', '-xf', '/mnt/e/AI2/linux-elish-7.3.8.tar', '-C', str(work)], check=True, timeout=120)
src = work / 'linux-elish-7.3.8'
s64 = src / 'arch/arm64/tools/syscall_64.tbl'
print('After GNU tar: syscall_64.tbl is_symlink =', s64.is_symlink(), 'exists =', s64.exists(), 'readlink =', os.readlink(s64) if s64.is_symlink() else None)

# Remove 0000 workaround patch if it was created in repo
p0000 = REPO / 'kernel/patches/0000-fix-kbuild-generic-syscall-table.patch'
if p0000.exists():
    p0000.unlink()

# Apply ONLY 0001 clean kernel patch
r1 = sp.run(['git', 'apply', '--check', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src, capture_output=True, text=True)
print('0001 apply check on clean GNU-tar source:', r1.returncode, r1.stderr.strip())
assert r1.returncode == 0
sp.run(['git', 'apply', str(REPO / 'kernel/patches/0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch')], cwd=src, check=True)

# Save clean config from our verified k738 config with non-initramfs default
k738 = Path('/home/yeisu/k738/linux-elish-7.3.8')
cfg = (k738 / '.config').read_text()
# Use scripts/config to cleanly set non-initramfs disk boot options
shutil.copyfile(k738 / '.config', src / '.config')
sp.run(['scripts/config', '--file', '.config',
        '--set-str', 'INITRAMFS_SOURCE', 'usr/default_cpio_list',
        '--disable', 'INITRAMFS_FORCE',
        '--enable', 'CMDLINE_FORCE',
        '--set-str', 'CMDLINE', 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyMSM0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'], cwd=src, check=True)

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'): env.pop(k, None)
make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
sp.run(make_base + ['olddefconfig'], cwd=src, env=env, check=True, timeout=120)

log = Path('/tmp/standard-tar-build-738.log').open('w')
print('Running full clean compile of Image + CSOT DTB + BOE DTB...', flush=True)
r = sp.run(make_base + ['-j8', 'Image', 'qcom/sm8250-xiaomi-elish-csot.dtb', 'qcom/sm8250-xiaomi-elish-boe.dtb'], cwd=src, env=env, stdout=log, stderr=sp.STDOUT, timeout=1800)
print('FULL CLEAN COMPILE RC:', r.returncode)
if r.returncode != 0:
    lines = Path('/tmp/standard-tar-build-738.log').read_text(errors='replace').splitlines()
    print('\n'.join([l for l in lines if 'error:' in l or 'Error' in l][:25]))
    print('\n'.join(lines[-25:]))
    raise SystemExit(1)

img = src / 'arch/arm64/boot/Image'
csot = src / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
boe = src / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-boe.dtb'
print('PROVEN FROM-SCRATCH BUILD SUCCESS:')
print('  Image:', img.stat().st_size, 'magic:', img.read_bytes()[56:60])
print('  CSOT dtb:', csot.stat().st_size, 'BOE dtb:', boe.stat().st_size)

stage = Path('/mnt/e/AI2/tmp/elish-public-release-assets')
stage.mkdir(parents=True, exist_ok=True)
shutil.copyfile(img, stage / 'Image-7.3.8-elish-csot-ufs')
shutil.copyfile(csot, stage / 'sm8250-xiaomi-elish-csot.dtb')
shutil.copyfile(boe, stage / 'sm8250-xiaomi-elish-boe.dtb')
shutil.copyfile(src / '.config', stage / 'config-7.3.8-elish')
shutil.copyfile(src / '.config', REPO / 'kernel/configs/defconfig-elish-7.3.8.config')
(REPO / 'kernel/patches/series').write_text('0001-elish-7.3.8-rcpc-pac-initmem-drm-orientation.patch\n', encoding='utf-8')
print('Saved proven kernel binary to release staging and clean .config into kernel/configs/.')
