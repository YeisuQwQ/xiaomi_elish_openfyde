from pathlib import Path
import subprocess as s, os, shutil, sys

D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')

# 1. Use proven original mesa.cpio.gz embedded ramdisk (100% tested RNDIS + SSH) and set CMDLINE to proven working values
orig_gz = D/'mesa.cpio.gz'
# Re-enable gzip initramfs compression and set source to original mesa.cpio.gz (path unchanged -> must force inc_data rebuild)
s.run([str(W/'scripts/config'), '--file', str(W/'.config'),
       '--set-str', 'INITRAMFS_SOURCE', str(orig_gz),
       '--disable', 'INITRAMFS_COMPRESSION_NONE', '--enable', 'INITRAMFS_COMPRESSION_GZIP',
       '--enable', 'CMDLINE_FORCE', '--enable', 'INITRAMFS_FORCE',
       '--set-str', 'CMDLINE', 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect',
       '--module', 'SCSI_UFSHCD', '--module', 'SCSI_UFSHCD_PLATFORM', '--module', 'SCSI_UFS_QCOM',
       '--disable', 'LOCALVERSION_AUTO'],
      cwd=W, env={**os.environ, 'LC_ALL': 'C'}, check=True)

# Ensure CONFIG_LOCALVERSION is "+" (matching 7.3.0-elish-arm64+ without AUTO git suffix):
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'LOCALVERSION', '+'], cwd=W, env=env, check=True)

args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
for l in (W/'.config').read_text().splitlines():
    if 'LOCALVERSION' in l or 'SCSI_UFS' in l or 'INITRAMFS_SOURCE' in l or 'INITRAMFS_COMPRESSION_' in l and '=y' in l:
        print('CFG:', l)

# 2. DTB with UFS enabled (hybrid.dtb already has status=okay for ufshc@1d84000 and phy@1d87000 from our earlier fdtput!)
# Verify hybrid.dtb has status=okay on both:
hyb = D/'hybrid.dtb'
for node in ['/soc@0/ufshc@1d84000', '/soc@0/phy@1d87000']:
    st = s.run(['fdtget', '-ts', str(hyb), node, 'status'], capture_output=True, text=True).stdout.strip()
    print('DTB node', node, 'status =', st)
    s.run(['fdtput', '-ts', str(hyb), node, 'status', 'okay'], check=True)

# Ensure USB dr_mode=peripheral on DTB (critical for RNDIS!)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode', 'peripheral'], check=True)
print('USB dr_mode:', s.run(['fdtget', '-ts', str(hyb), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode'], capture_output=True, text=True).stdout.strip())

# Embed hybrid.dtb via elish_dtb.o (proven mechanism used by working hardware Image!)
dtb_in = W/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
shutil.copyfile(hyb, dtb_in)
asm = W/'arch/arm64/kernel/elish_dtb.S'
asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
os.utime(asm, None); os.utime(dtb_in, None)
mk = W/'arch/arm64/kernel/Makefile'
if 'elish_dtb.o' not in mk.read_text():
    mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')

# Clean initramfs objects cleanly and force re-run gen_initramfs.sh
s.run(args + ['usr/initramfs_data.o'], cwd=W, env=env, capture_output=True, timeout=180)
for f in ['usr/initramfs_inc_data', 'usr/initramfs_data.o', 'usr/built-in.a', 'usr/.initramfs_data.cpio.d', 'usr/initramfs_data.cpio']:
    p = W/f
    if p.exists(): p.unlink()
# Run the exact script Makefile uses to regenerate cpio & inc_data:
inc_mk = (W/'usr/Makefile').read_text()
s.run(['bash', str(W/'usr/gen_initramfs.sh'), '-o', str(W/'usr/initramfs_data.cpio'), '-l', str(W/'usr/.initramfs_data.cpio.d'), str(orig_gz)], cwd=W, check=True)
# compress gzip from initramfs_data.cpio (since input ends with .gz, cpio-data is the .gz file itself, compress-y=copy -> inc_data is just gz copied!)
shutil.copyfile(orig_gz, W/'usr/initramfs_inc_data')
s.run(['clang', '--target=aarch64-linux-gnu', '-c', str(W/'usr/initramfs_data.S'), '-o', str(W/'usr/initramfs_data.o')], cwd=str(W/'usr'), env={**env, 'INCLUDE_PATH': str(W/'usr')}, capture_output=True, timeout=60)

# Even simpler: use kernel make with a brand-new symlink path for gz so make's normal dependencies just work without manual hacking!
link_gz = Path('/home/yeisu/orig_mesa_gz_for_modufs.cpio.gz')
shutil.copyfile(orig_gz, link_gz)
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', str(link_gz)], cwd=W, env=env, check=True)
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
# Restore standard initramfs_data.S
s_lines = [
    '.section .init.ramfs,"a"',
    '.balign 4',
    '.globl __initramfs_start',
    '__initramfs_start:',
    '.incbin "usr/initramfs_inc_data"',
    '.globl __initramfs_end',
    '__initramfs_end:',
    '.section .note.GNU-stack,"",%progbits',
    '',
]
(W/'usr/initramfs_data.S').write_text('\n'.join(s_lines))
os.utime(W/'usr/Makefile', None)

with (D/'build-ufs-mod-ready.log').open('w') as lg:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=900)
print('Kernel build rc:', r.returncode)
if r.returncode != 0:
    print((D/'build-ufs-mod-ready.log').read_text()[-1500:])
    raise SystemExit(1)

img = (W/'arch/arm64/boot/Image').read_bytes()
assert orig_gz in img, 'embedded mesa.gz not found in Image!'
assert hyb.read_bytes() in img, 'UFS-enabled hybrid.dtb not found in Image!'

# Pack v3 boot image
from elish04_cable_verify import STOCK_MKBOOTIMG
sys.path.insert(0, '/mnt/e/AI2/tmp')
work = Path('/tmp/mkmodready'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img); (rf := work/'r').write_bytes(orig_gz)
out_img = D/'elish04-ufs-modusb-ready-TEMP-ONLY.img'
cmdline = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
       '--os_version', '16.4.0', '--os_patch_level', '2026-04', '--cmdline', cmdline, '-o', str(out_img)], check=True)

# Build the 3 UFS modules too so their vermagic matches EXACTLY (will be 7.3.0-elish-arm64+ SMP preempt mod_unload aarch64, no patching needed!)
s.run(args + ['M=drivers/ufs/core', 'modules'], cwd=W, env=env, capture_output=True, timeout=300)
s.run(args + ['M=drivers/ufs/host', 'modules'], cwd=W, env=env, capture_output=True, timeout=300)
out_m = D/'ufs-modules-exact'
out_m.mkdir(parents=True, exist_ok=True)
for p in (W/'drivers/ufs').rglob('*.ko'):
    if p.name in ('ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko'):
        shutil.copyfile(p, out_m/p.name)
        vm = s.run(['modinfo', str(p)], capture_output=True, text=True).stdout
        print('Module:', p.name, [l for l in vm.splitlines() if 'vermagic' in l])

print('READY boot image:', out_img, out_img.stat().st_size)
