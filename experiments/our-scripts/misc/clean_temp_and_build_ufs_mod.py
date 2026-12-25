from pathlib import Path
import subprocess as s, shutil, os, struct, time

# Clean ONLY our temporary artifacts created during this session (leave user project dirs untouched!)
to_remove = [
    '/tmp/k738-mods-install', '/tmp/k738-mods-clean', '/tmp/ufs-mod-stage',
    '/tmp/elish_7378', '/tmp/disk-build-v1', '/tmp/disk-rootfs-mnt', '/tmp/final-mnt', '/tmp/chk-disk-mnt',
    '/home/yeisu/disk-build-elish/mnt738', '/home/yeisu/disk-build-elish/mnt',
    '/tmp/pac.o', '/tmp/i.bin',
]
for p in to_remove:
    shutil.rmtree(p, ignore_errors=True)

# Check big files in /home/yeisu created by us (rootfs copies / cpio files):
for p in Path('/home/yeisu').glob('*.cpio*'):
    print('existing cpio in home:', p, p.stat().st_size)

# Run trim on WSL ext4 if possible to free sparse space? fstrim only shrinks VHDX online on newer WSL if supported, skip to avoid issues.
s.run(['df', '-h', '/tmp'], check=False)

# Now build 7.3.8 with UFS = m (module) so static UFS probe cannot hang early boot!
SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in ['SCSI_UFSHCD', 'SCSI_UFSHCD_PLATFORM', 'SCSI_UFS_QCOM']:
    s.run(scfg + ['--module', sym], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print('UFS config now:', [l for l in (SRC/'.config').read_text().splitlines() if 'SCSI_UFSHCD' in l or 'SCSI_UFS_QCOM' in l])

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=1200)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

# Build UFS modules via `make M=... modules`? Earlier M= gave modpost duplicate because Module.symvers from clean build was present; instead build full modules_install into a clean temp dir and grab UFS + wifi modules (they are already built from previous run!)
r_m = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'modules'], cwd=SRC, env=env, capture_output=True, text=True, timeout=1200)
print('modules build rc:', r_m.returncode)
if r_m.returncode != 0:
    print(r_m.stdout[-1200:])
    raise SystemExit(1)

out_m = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738')
out_m.mkdir(parents=True, exist_ok=True)
for ko in (SRC/'drivers/ufs').rglob('*.ko'):
    if ko.name in ('ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'):
        shutil.copyfile(ko, out_m/ko.name)
        print('Saved UFS module:', ko.name, ko.stat().st_size)
# Also save wifi modules if built as =m:
for ko in (SRC/'drivers/net/wireless').rglob('ath11k*.ko'):
    shutil.copyfile(ko, out_m/ko.name)
    print('Saved WiFi module:', ko.name, ko.stat().st_size)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
assert kimg[56:60] == b'ARMd'

# Remove the 35s auto-reboot hook from init/main.c BEFORE final image? Wait: for THIS TEST, KEEP the 35s auto-reboot hook!
# Because our hypothesis is: static UFS caused early hang before late_initcall. If UFS=m boots cleanly and runs init, the 35s hook will fire and reboot back to Fastboot AUTOMATICALLY with pstore logs!
# Let's TEST that in a 2-minute hands-free loop!
d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = Path('/home/yeisu/mesa_fixed_init_738.cpio.gz').read_bytes()
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-UFSMOD-AUTOTEST.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed UFS-module auto-test image:', out_p, out_p.stat().st_size)
