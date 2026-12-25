from pathlib import Path
import subprocess as s, os, struct, time

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
s.run(scfg + ['--disable', 'PSTORE_COMPRESS'], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=900)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
gz_path = Path('/home/yeisu/mesa_fixed_init_738.cpio.gz')
assert gz_path.read_bytes() in kimg, 'fixed ramdisk missing!'

cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
import sys
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mk738nc'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kimg)
(rf := work/'r').write_bytes(gz_path.read_bytes())
out_p = D/'fydeos-7.3.8-RAM-NOCOMP-BOOT.img'
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', '12.0.0', '--os_patch_level', '2023-01', '--cmdline', cmdline, '-o', str(out_p)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed uncompressed-pstore boot image:', out_p, out_p.stat().st_size)
