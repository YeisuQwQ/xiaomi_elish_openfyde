from pathlib import Path
import subprocess as s, os, time

SRC = Path('/home/user/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in ['SCSI_UFSHCD', 'SCSI_UFSHCD_PLATFORM', 'SCSI_UFS_QCOM']:
    s.run(scfg + ['--module', sym], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print('UFS config:', [l for l in (SRC/'.config').read_text().splitlines() if 'SCSI_UFSHCD' in l or 'SCSI_UFS_QCOM' in l])

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=900)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

# Also build UFS modules into a folder on E: so we can insmod them once 7.3.8 boots!
inst = Path('/tmp/k738-ufs-only')
import shutil
if inst.exists(): shutil.rmtree(inst)
for sub in ['drivers/ufs/core', 'drivers/ufs/host']:
    s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'M=' + sub, 'modules'], cwd=SRC, env=env, capture_output=True, timeout=300)

out_m = Path('/tmp/elish-build/elish-r150-cable/ufs-modules-738')
out_m.mkdir(parents=True, exist_ok=True)
for ko in (SRC/'drivers/ufs').rglob('*.ko'):
    if ko.name in ('ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'):
        shutil.copyfile(ko, out_m/ko.name)
        print('Built 7.3.8 UFS module:', ko.name, ko.stat().st_size)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
assert kimg[56:60] == b'ARMd'
print('Image size:', len(kimg))

# Pack with EXACT GOOD HEADER TEMPLATE (os_version=503318076, non-null original ramdisk from proven good image)
# Use exact good header so we eliminate ANY header-related difference
d = Path('/tmp/elish-build/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = Path('/home/user/mesa_fixed_init_738.cpio.gz').read_bytes()
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-UFSCMOD-test-boot.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed UFS-module test boot image:', out_p, out_p.stat().st_size)
