from pathlib import Path
import subprocess as s, os, sys

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Enable CONFIG_KERNEL_GZIP=y
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
s.run(scfg + ['--enable', 'KERNEL_GZIP'], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print([l for l in (SRC/'.config').read_text().splitlines() if 'KERNEL_' in l and ('GZIP' in l or 'NONE' in l)])

# Build arch/arm64/boot/Image.gz via `make Image.gz`? Kernel Makefile target is `Image.gz` -> use `make Image.gz`
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image.gz'], cwd=SRC, env=env, capture_output=True, text=True, timeout=900)
print('make Image.gz rc', r.returncode, r.stdout[-500:], r.stderr[-500:])
if r.returncode != 0:
    # Manual gzip with mtime=0 is identical to kernel's gzip rule (`gzip -n -f -9`)!
    s.run(['gzip', '-n', '-f', '-9', '-k', str(SRC/'arch/arm64/boot/Image')], check=True)

gz_path = SRC/'arch/arm64/boot/Image.gz'
kbytes = gz_path.read_bytes()
print('Image.gz size:', len(kbytes))

# Kernel cmdline embedded? With CMDLINE_FORCE=n, kernel appends header cmdline to bootloader cmdline. To be extra sure root=/dev/sda36 is used, ALSO append our DTB via elish_dtb.o (our kernel already has __elish_dtb embedded? Check if elish_dtb.o exists in 7.3.8 tree: earlier 7.3.8 source from tar does NOT have elish_dtb.o unless setup.c uses it!)
# Check 7.3.8 setup.c to see how it selects FDT! Critical: does 7.3.8 use FDT passed by ABL (bootloader FDT) or appended DTB?
setup_c = (SRC/'arch/arm64/kernel/setup.c').read_text()
import re
for l in setup_c.splitlines():
    if 'fdt' in l.lower() and ('early_init_dt_scan' in l or 'dtb' in l.lower() or 'phandle' in l.lower()):
        if 'early_init_dt_scan' in l or 'setup_machine_fdt' in l or 'initial_boot_params' in l:
            print('SETUP FDT:', l.strip()[:120])
i = setup_c.find('setup_machine_fdt')
print(setup_c[i:i+1600])

sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
rd_orig = (D/'mesa.cpio.gz').read_bytes()
cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'

work = Path('/tmp/mk738gz'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kbytes)
(rf := work/'r').write_bytes(rd_orig)
out_img = D/'fydeos-7.3.8-gz-disk-boot.img'
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', '12.0.0', '--os_patch_level', '2023-01', '--cmdline', cmdline, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed Image.gz boot image:', out_img, out_img.stat().st_size)
