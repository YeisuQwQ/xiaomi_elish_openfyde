from pathlib import Path
import subprocess as s
import os, sys

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install')

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Disable CMDLINE_FORCE and INITRAMFS_FORCE, clear INITRAMFS_SOURCE so external ramdisk & external cmdline are used!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'),
       '--disable', 'CMDLINE_FORCE',
       '--disable', 'INITRAMFS_FORCE',
       '--set-str', 'INITRAMFS_SOURCE', ''], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)

cfg = (W/'.config').read_text()
for l in cfg.splitlines():
    if 'CMDLINE_FORCE' in l or 'INITRAMFS_FORCE' in l or 'INITRAMFS_SOURCE' in l or l.startswith('CONFIG_CMDLINE='):
        print('CFG:', l)

with (W/'build-clean-writer.log').open('w') as log:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=log, stderr=s.STDOUT, timeout=3600)
print('kernel build rc', r.returncode)
assert r.returncode == 0

kernel = (W/'arch/arm64/boot/Image').read_bytes()
print('kernel bytes:', len(kernel))

sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
gz = (D/'http-writer.cpio.gz').read_bytes()
work = Path('/tmp/mkcleanw')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kernel)
(rf := work/'r').write_bytes(gz)
out_img = D/'clean-http-writer-boot.img'
cmdline = 'rdinit=/init root=/dev/ram0 console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off clk_ignore_unused pd_ignore_unused'
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', cmdline, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Clean HTTP writer boot image:', out_img, out_img.stat().st_size)
