from pathlib import Path
import shutil, subprocess as s

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
out_m = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738')
out_m.mkdir(parents=True, exist_ok=True)

# Check which UFS modules are already built:
for ko in (SRC/'drivers/ufs').rglob('*.ko'):
    print('Found UFS ko:', ko.relative_to(SRC), ko.stat().st_size)
    shutil.copyfile(ko, out_m/ko.name)

# If not built yet, build ONLY the specific targets via `make drivers/ufs/core/ufshcd-core.ko` etc. (without modpost dup issue: pass KBUILD_MODPOST_NOFINAL=1? Simpler run `make M=drivers/ufs/core modules` without Module.symvers conflict since clean build had core=y; remove Module.symvers temporarily?)
for sub in ['drivers/ufs/core', 'drivers/ufs/host']:
    if not list((SRC/sub).glob('*.ko')):
        print(f'Building only {sub}...')
        r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', f'{sub}/'], capture_output=True, text=True, timeout=300)
        print('rc', r.returncode, r.stdout[-300:], r.stderr[-300:])

for ko in (SRC/'drivers/ufs').rglob('*.ko'):
    shutil.copyfile(ko, out_m/ko.name)
    print('Collected UFS module to E:', ko.name, ko.stat().st_size)

# Pack boot image
kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
assert kimg[56:60] == b'ARMd'
d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = Path('/home/yeisu/mesa_fixed_init_738.cpio.gz').read_bytes()
import struct
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-UFSMOD-AUTOTEST.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed UFS-module auto-test image:', out_p, out_p.stat().st_size)
