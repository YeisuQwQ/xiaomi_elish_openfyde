from pathlib import Path
import subprocess as s, os, shutil, sys

D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

orig_gz = D/'mesa.cpio.gz'
fresh_link = Path('/home/yeisu/mesa_orig_fresh_for_ufs.cpio.gz')
shutil.copyfile(orig_gz, fresh_link)

s.run([str(W/'scripts/config'), '--file', str(W/'.config'),
       '--set-str', 'INITRAMFS_SOURCE', str(fresh_link),
       '--disable', 'INITRAMFS_COMPRESSION_NONE', '--enable', 'INITRAMFS_COMPRESSION_GZIP',
       '--enable', 'CMDLINE_FORCE', '--enable', 'INITRAMFS_FORCE',
       '--set-str', 'CMDLINE', 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect',
       '--module', 'SCSI_UFSHCD', '--module', 'SCSI_UFSHCD_PLATFORM', '--module', 'SCSI_UFS_QCOM',
       '--disable', 'LOCALVERSION_AUTO', '--set-str', 'LOCALVERSION', '-elish-arm64+'], cwd=W, env=env, check=True)

args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)

# Clean usr build artifacts cleanly via make clean on usr
s.run(['bash', '-c', f'rm -f {W}/usr/initramfs_data.cpio {W}/usr/initramfs_inc_data {W}/usr/initramfs_data.o {W}/usr/built-in.a {W}/usr/.initramfs_data.cpio.d {W}/usr/.initramfs_inc_data.cmd {W}/usr/.initramfs_data.o.cmd {W}/usr/.initramfs_data.cpio.cmd {W}/usr/.built-in.a.cmd'], check=True)

# Restore standard initramfs_data.S (standard upstream ARM64 version)
sz_val = (W/'usr/initramfs_inc_data').stat().st_size if (W/'usr/initramfs_inc_data').exists() else 0
(W/'usr/initramfs_data.S').write_text('\n'.join([
    '.section .init.ramfs,"a"',
    '.balign 4',
    '.incbin "usr/initramfs_inc_data"',
    '.section .init.ramfs.info,"a"',
    '.balign 8',
    f'.quad {sz_val}',
    '.section .note.GNU-stack,"",%progbits',
    '',
]))

hyb = D/'hybrid.dtb'
for node in ['/soc@0/ufshc@1d84000', '/soc@0/phy@1d87000']:
    s.run(['fdtput', '-ts', str(hyb), node, 'status', 'okay'], check=True)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode', 'peripheral'], check=True)

dtb_in = W/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
shutil.copyfile(hyb, dtb_in)
asm = W/'arch/arm64/kernel/elish_dtb.S'
asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
os.utime(asm, None); os.utime(dtb_in, None)
mk = W/'arch/arm64/kernel/Makefile'
if 'elish_dtb.o' not in mk.read_text():
    mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')

# Ensure inc_data exists before generating asm so sz_val is exact (orig_gz length)
(W/'usr/initramfs_inc_data').write_bytes(orig_gz.read_bytes())
(W/'usr/initramfs_data.S').write_text('\n'.join([
    '.section .init.ramfs,"a"',
    '.balign 4',
    '.incbin "usr/initramfs_inc_data"',
    '.section .rodata,"a"',
    '.balign 8',
    '.globl __initramfs_size',
    '__initramfs_size:',
    f'.quad {len(orig_gz.read_bytes())}',
    '.section .note.GNU-stack,"",%progbits',
    '',
]))

with (D/'build-ufs-mod-clean.log').open('w') as lg:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=900)
print('kernel build rc:', r.returncode)
if r.returncode != 0:
    print((D/'build-ufs-mod-clean.log').read_text()[-1500:])
    raise SystemExit(1)

img = (W/'arch/arm64/boot/Image').read_bytes()
assert orig_gz.read_bytes() in img, 'orig mesa.cpio.gz not embedded!'
assert hyb.read_bytes() in img, 'hybrid.dtb not embedded!'

sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkmodok'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img); (rf := work/'r').write_bytes(orig_gz.read_bytes())
out_img = D/'elish04-ufs-modusb-ready-TEMP-ONLY.img'
cmdline = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
       '--os_version', '16.4.0', '--os_patch_level', '2026-04', '--cmdline', cmdline, '-o', str(out_img)], check=True)

# Build exact UFS modules matching this kernel's vermagic
s.run(args + ['M=drivers/ufs/core', 'modules'], cwd=W, env=env, capture_output=True, timeout=300)
s.run(args + ['M=drivers/ufs/host', 'modules'], cwd=W, env=env, capture_output=True, timeout=300)
out_m = D/'ufs-modules-exact'
out_m.mkdir(parents=True, exist_ok=True)
for p in (W/'drivers/ufs').rglob('*.ko'):
    if p.name in ('ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'):
        shutil.copyfile(p, out_m/p.name)
        vm = s.run(['modinfo', str(p)], capture_output=True, text=True).stdout
        print('Module:', p.name, [l for l in vm.splitlines() if 'vermagic' in l])

print('READY:', out_img, out_img.stat().st_size)
