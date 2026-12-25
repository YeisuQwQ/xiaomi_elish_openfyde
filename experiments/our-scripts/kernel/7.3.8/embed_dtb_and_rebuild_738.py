from pathlib import Path
import subprocess as s, os, shutil

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# 1. Set ATH11K and ATH11K_PCI and POWER_SEQUENCING_QCOM_WCN to modules =m so they load AFTER root is mounted (firmware available!)
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
for sym in ['ATH11K', 'ATH11K_PCI', 'POWER_SEQUENCING_QCOM_WCN', 'QCOM_WCNSS_PIL', 'QCOM_WCNSS_CTRL']:
    s.run(scfg + ['--module', sym] if sym.startswith('ATH11K') or sym.startswith('POWER_') else scfg + ['--enable', sym], cwd=SRC, env=env, check=False)
# Use simple explicit commands for exactness:
s.run(scfg + ['--module', 'ATH11K'], cwd=SRC, env=env, check=True)
s.run(scfg + ['--module', 'ATH11K_PCI'], cwd=SRC, env=env, check=True)
s.run(scfg + ['--enable', 'POWER_SEQUENCING'], cwd=SRC, env=env, check=True)
s.run(scfg + ['--enable', 'POWER_SEQUENCING_QCOM_WCN'], cwd=SRC, env=env, check=True)  # built-in pwrseq core & qcom wcn is fine (it powers up before device probe, doesn't need rootfs firmware!)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
print('ATH11K lines:', [l for l in (SRC/'.config').read_text().splitlines() if 'ATH11K' in l and l.startswith('CONFIG_')])

# 2. Prepare DTB: start from hybrid-738-merge.dtb (has real memory, UFS okay with verified regulators, USB peripheral high-speed, CSOT mainline panel & touch)
dtb_src = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/hybrid.dtb')
hyb = Path('/home/yeisu/hybrid-738-final.dtb')
shutil.copyfile(dtb_src, hyb)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode', 'peripheral'], check=True)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/usb@a6f8800/usb@a600000', 'maximum-speed', 'high-speed'], check=True)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/ufshc@1d84000', 'status', 'okay'], check=True)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/phy@1d87000', 'status', 'okay'], check=True)
# Rotation 0 on panel DT nodes if rotation prop exists:
r_nodes = s.run(['fdtget', '-l', str(hyb), '/'], capture_output=True, text=True).stdout
for n in s.run(['fdtget', '-l', str(hyb), '/soc@0'], capture_output=True, text=True).stdout.splitlines():
    pass
# Set panel orientation quirk / DTB orientation if any 'rotation' property exists anywhere:
out_nodes = s.run(['bash', '-c', f'fdtget -l {hyb} / && for sub in $(fdtget -l {hyb} /soc@0); do echo /soc@0/$sub; done'], capture_output=True, text=True).stdout.splitlines()
for nd in out_nodes:
    props = s.run(['fdtget', '-p', str(hyb), nd], capture_output=True, text=True).stdout.split()
    if 'rotation' in props and ('panel' in nd or 'dsi' in nd):
        s.run(['fdtput', '-t', 'x', str(hyb), nd, 'rotation', '0x00'], check=True)

# Embed via elish_dtb.S + head.S override (same proven mechanism as 7.3.0!)
shutil.copyfile(hyb, SRC/'arch/arm64/boot/dts/qcom/elish-embed.dtb')
(SRC/'arch/arm64/kernel/elish_dtb.S').write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
mk = SRC/'arch/arm64/kernel/Makefile'
if 'elish_dtb.o' not in mk.read_text():
    mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')

# Edit head.S preserve_boot_args to copy __elish_dtb into x21 (bootloader FDT area) and point x21 to __elish_dtb
hs = SRC/'arch/arm64/kernel/head.S'
ht = hs.read_text()
old = '''SYM_CODE_START_LOCAL(preserve_boot_args)
	mov	x21, x0				// x21=FDT
'''
new = '''SYM_CODE_START_LOCAL(preserve_boot_args)
	adr_l	x21, __elish_dtb		// x21=FDT (embedded elish mainline DTB)
'''
assert old in ht, 'preserve_boot_args anchor not found'
ht = ht.replace(old, new, 1)
ht = ht.replace('SYM_CODE_END(preserve_boot_args)', 'SYM_CODE_END(preserve_boot_args)', 1)
if '.extern __elish_dtb' not in ht:
    ht = ht.replace('SYM_CODE_END(preserve_boot_args)', 'SYM_CODE_END(preserve_boot_args)\n.extern __elish_dtb', 1)
hs.write_text(ht)
print('Patched head.S to use embedded __elish_dtb')

# Build Image (incremental, should be fast!) and modules (for WiFi)
with open('/home/yeisu/k738-build5.log', 'w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=1800)
print('Image build rc:', r.returncode)
if r.returncode != 0:
    print(Path('/home/yeisu/k738-build5.log').read_text()[-1500:])
    raise SystemExit(1)

# Build all modules (so we have ath11k.ko and ath11k_pci.ko matching exact kernel release!)
r2 = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'modules'], cwd=SRC, env=env, capture_output=True, text=True, timeout=1800)
print('Modules build rc:', r2.returncode)
if r2.returncode != 0:
    print(r2.stdout[-1500:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
print('Final 7.3.8 Image size:', len(kimg), 'contains embedded dtb?', hyb.read_bytes() in kimg, 'magic:', kimg[56:60])
assert kimg[56:60] == b'ARMd'

# Pack with EXACT good header template (already verified to Boot OKAY after fastboot reboot bootloader!)
d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = b'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect\x00'
hdr[44:] = cmdline + b'\x00' * (1536 - len(cmdline))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
import struct
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out = align(bytes(hdr)) + align(kimg) + align(ramdisk)
out_p = d/'fydeos-7.3.8-DISK-FINAL-boot.img'
out_p.write_bytes(out)
print('Packed final disk boot image:', out_p, out_p.stat().st_size)

# Package WiFi modules into E: drive folder for pushing into physical rootfs
mod_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738')
mod_out.mkdir(parents=True, exist_ok=True)
import shutil
for sub in (SRC/'drivers').rglob('*.ko'):
    if any(k in sub.name for k in ('ath11k', 'ath11k_pci', 'pwrseq', 'qca')):
        shutil.copyfile(sub, mod_out/sub.name)
        print('Collected module:', sub.name, sub.stat().st_size)
# Also collect modules via modules_install into a dir and get ALL modules matching KREL so rootfs has complete module set!
KREL = s.run(['make', '-s', 'ARCH=arm64', 'kernelrelease'], cwd=SRC, env=env, capture_output=True, text=True).stdout.strip()
print('KREL =', KREL)
inst_dir = Path('/tmp/k738-mods-install')
if inst_dir.exists():
    shutil.rmtree(inst_dir)
s.run(['make', 'ARCH=arm64', 'INSTALL_MOD_PATH=' + str(inst_dir), 'modules_install'], cwd=SRC, env=env, check=True, capture_output=True, timeout=300)
# Tar it up and copy to E: drive so we can unpack into physical rootfs /lib/modules/
import tarfile
tar_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/modules-738.tar.gz')
with tarfile.open(tar_out, 'w:gz') as tf:
    tf.add(inst_dir/'lib/modules'/KREL, arcname=f'lib/modules/{KREL}')
print('Saved modules archive:', tar_out, tar_out.stat().st_size)
