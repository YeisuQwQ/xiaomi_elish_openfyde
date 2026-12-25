from pathlib import Path
import subprocess as s, struct, hashlib, sys

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
# Take proven ramos kernel Image-hardware (which embeds working mesa.cpio.gz RAM + RNDIS + SSH initramfs)
# and swap DTB with UFS-enabled hybrid.dtb and enable UFS config without removing embedded initramfs!
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')

# Put embedded initramfs back to OUT/mesa.cpio.gz so RAM + RNDIS + SSH boots identically to before!
env = {**__import__('os').environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', str(d/'mesa.cpio.gz')], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
with (d/'build-ufs-ramos.log').open('w') as log:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=log, stderr=s.STDOUT, timeout=3600)
print('build rc', r.returncode)
assert r.returncode == 0

raw = (W/'arch/arm64/boot/Image').read_bytes()
print('kernel bytes', len(raw), 'contains mesa initramfs?', (d/'mesa.cpio.gz').read_bytes() in raw, 'contains hybrid dtb?', (d/'hybrid.dtb').read_bytes() in raw)

out_img = d/'elish04-ufs-ramos-boot-TEMP-ONLY.img'
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
import elish04_cable_build as c

work = Path('/tmp/mkufsboot')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(raw)
(rf := work/'r').write_bytes((d/'mesa.cpio.gz').read_bytes())
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed UFS RAMOS boot image:', out_img, out_img.stat().st_size)
