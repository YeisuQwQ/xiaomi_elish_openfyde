from pathlib import Path
import subprocess as s
import os, shutil

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')

# Enable UFS controller in DTB (so module binds to it when insmod'd), keep SCSI_UFSHCD=m and PHY built-in
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Ensure PHY driver is built-in (=y) since ufshcd-qcom depends on phy symbols!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--enable', 'PHY_QCOM_QMP_UFS', '--module', 'SCSI_UFSHCD', '--module', 'SCSI_UFSHCD_PLATFORM', '--module', 'SCSI_UFS_QCOM'], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)

# Embed mesa.cpio.gz initramfs (which is proven to give RNDIS + HTTP download of RAM environment)
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', str(D/'mesa.cpio.gz')], cwd=W, env=env, check=True)
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)

with (D/'build-modufs.log').open('w') as log:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=log, stderr=s.STDOUT, timeout=3600)
print('kernel build rc', r.returncode)
assert r.returncode == 0

# Now build ONLY the 3 UFS modules via modules_install into a staging dir (clean Module.symvers so no duplicate errors!)
mod_stage = Path('/tmp/ufs-mod-stage')
if mod_stage.exists():
    shutil.rmtree(mod_stage)
r = s.run(args + ['modules', 'INSTALL_MOD_PATH=' + str(mod_stage), 'INSTALL_MOD_DIR=ufs-extra'], cwd=W, env=env, capture_output=True, text=True, timeout=600)
# Only build specific dirs to avoid building all 551 modules? Use dir targets:
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false',
           'M=drivers/ufs/core', 'modules'], cwd=W, env=env, capture_output=True, text=True, timeout=300)
print('core make rc', r.returncode, r.stdout[-300:], r.stderr[-300:])
r2 = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false',
           'M=drivers/ufs/host', 'modules'], cwd=W, env=env, capture_output=True, text=True, timeout=300)
print('host make rc', r2.returncode, r2.stdout[-300:], r2.stderr[-300:])

out_m = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules')
out_m.mkdir(parents=True, exist_ok=True)
for p in (W/'drivers/ufs').rglob('*.ko'):
    if p.name in ('ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'):
        shutil.copyfile(p, out_m/p.name)
        print('Saved module:', p.name, p.stat().st_size)

# Pack boot image
import sys
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
import elish04_cable_build as c

img_bytes = (W/'arch/arm64/boot/Image').read_bytes()
work = Path('/tmp/mkmodufs')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img_bytes)
(rf := work/'r').write_bytes((D/'mesa.cpio.gz').read_bytes())
out_img = D/'elish04-modufs-boot-TEMP-ONLY.img'
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed modufs boot img:', out_img, out_img.stat().st_size)
