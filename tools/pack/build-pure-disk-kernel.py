from pathlib import Path
import subprocess as s, os, shutil, sys

W = Path('/home/user/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
D = Path('/tmp/elish-build/elish-r150-cable/ramos-hw')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Static UFS + static ath11k WiFi + static regulatory firmware? (cfg80211 regulatory.db missing -> ignore it doesn't block wifi scan)
# CMDLINE_FORCE=y pointing to root=/dev/sda36 (exact device node, even more direct and faster than PARTLABEL scan!) rw rootwait init=/sbin/init
# Use root=PARTLABEL=linux? PARTLABEL lookup requires CONFIG_CMDLINE_PARTS or rootfs UUID; root=/dev/sda36 works reliably once sda partitions are scanned, or root=PARTUUID=16527f5d-572f-427b-9065-f67022d46aa5 (kernel built-in PARTUUID support via CONFIG_BLOCK -> root=PARTUUID= works natively without initramfs!). Use root=PARTUUID=... safest & independent of partition number!

# Check CONFIG_CMDLINE: with CMDLINE_FORCE=y kernel uses CONFIG_CMDLINE. Set it to physical root:
phys_cmd = 'root=PARTUUID=16527f5d-572f-427b-9065-f67022d46aa5 rw rootwait init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
s.run([str(W/'scripts/config'), '--file', str(W/'.config'),
       '--enable', 'SCSI_UFSHCD', '--enable', 'SCSI_UFSHCD_PLATFORM', '--enable', 'SCSI_UFS_QCOM',
       '--module', 'ATH11K', '--module', 'ATH11K_PCI',
       '--set-str', 'INITRAMFS_SOURCE', '',
       '--disable', 'INITRAMFS_FORCE',
       '--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', phys_cmd], cwd=W, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
for l in (W/'.config').read_text().splitlines():
    if 'SCSI_UFSHCD' in l or 'SCSI_UFS_QCOM' in l or 'ATH11K' in l or 'INITRAMFS_SOURCE' in l or l.startswith('CONFIG_CMDLINE='):
        print('CFG:', l)

# DTB: hybrid.dtb has UFS status=okay & USB peripheral & panel normal (already set). Ensure embedded:
hyb = D/'hybrid.dtb'
shutil.copyfile(hyb, W/'arch/arm64/boot/dts/qcom/elish-embed.dtb')
asm = W/'arch/arm64/kernel/elish_dtb.S'
asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
os.utime(asm, None); os.utime(W/'arch/arm64/boot/dts/qcom/elish-embed.dtb', None)

# Clear usr/initramfs_inc_data (no embedded initramfs) using standard tiny default cpio so kernel mounts real root and execs /sbin/init!
# Keep small default initramfs (kernel default_cpio_list) — it has NO /init so kernel falls back to mounting root= and exec'ing /sbin/init!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', str(W/'usr/default_cpio_list')], cwd=W, env=env, check=True)
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)

with (D/'build-pure-disk.log').open('w') as lg:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=900)
print('pure disk kernel build rc:', r.returncode)
if r.returncode != 0:
    print((D/'build-pure-disk.log').read_text()[-1500:])
    raise SystemExit(1)

img = (W/'arch/arm64/boot/Image').read_bytes()
out_img = D/'elish04-BOOT-FROM-DISK-LINUX.img'
sys.path.insert(0, '/tmp/elish-build')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkpuredisk'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img)
(rf := work/'r').write_bytes(b'')
s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
       '--os_version', '16.4.0', '--os_patch_level', '2026-04', '--cmdline', phys_cmd, '-o', str(out_img)], check=True)
print('Packed pure physical-disk boot image:', out_img, out_img.stat().st_size)
