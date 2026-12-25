from pathlib import Path
import subprocess as s
import os, shutil, json

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
W_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
hybrid = W_out/'hybrid.dtb'

# 1. Enable ufshc node status = okay
s.run(['fdtput', '-ts', str(hybrid), '/soc@0/ufshc@1d84000', 'status', 'okay'], check=True)
# Find phandle 0x76 (UFS phy) and enable it too!
dts = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(hybrid)], capture_output=True, text=True).stdout
# Find node with 'phandle = <0x76>;'
import re
lines = dts.splitlines()
cur_node = None
phy_node = None
for l in lines:
    m = re.match(r'\s*([\w@,._+-]+)\s*\{\s*$', l)
    if m:
        cur_node = m.group(1)
    if 'phandle = <0x76>;' in l and cur_node:
        phy_node = cur_node
        break
print('UFS PHY node name:', phy_node)
# Better: find full path of phy node via python dts path tracking
stack = []
phy_path = None
for l in lines:
    st = l.strip()
    m = re.match(r'^([\w@,._+-]+)\s*\{\s*$', st)
    if m:
        stack.append(m.group(1))
    elif st == '};':
        if stack:
            stack.pop()
    if 'phandle = <0x76>;' in st and stack:
        phy_path = '/' + '/'.join(stack)
        break
print('UFS PHY full path:', phy_path)
if phy_path:
    s.run(['fdtput', '-ts', str(hybrid), phy_path, 'status', 'okay'], check=True)
    print('Set status=okay on PHY', phy_path)

# Also check 'lqss@' / 'vreg' regulators needed by UFS? Usually pwrkey/regulators are okay; let's verify ufshc status:
dts2 = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(hybrid)], capture_output=True, text=True).stdout
i = dts2.find('ufshc@1d84000')
seg = dts2[i:i+1800]
for l in seg.splitlines():
    if 'status' in l or 'compatible' in l:
        print('UFSDTB:', l)

# Embed updated DTB into kernel build (elish_dtb.S)
dtb_in_src = W/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
asm = W/'arch/arm64/kernel/elish_dtb.S'
shutil.copyfile(hybrid, dtb_in_src)
asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
os.utime(asm, None)
os.utime(dtb_in_src, None)
mk = W/'arch/arm64/kernel/Makefile'
if 'elish_dtb.o' not in mk.read_text():
    mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']

# Remove embedded ramdisk initramfs? Keep it small (mesa.cpio.gz is tiny 515KB, fine, root=PARTLABEL=linux overrides initramfs when init= not specified, but our cmdline has init=/sbin/init which runs from real root AFTER initramfs is unpacked onto rootfs/ramfs!
# Wait: how Linux handles initramfs + root=:
# If initramfs is present, kernel unpacks it into ramfs, mounts root=/dev/... on /root, and runs /sbin/init from /root (real partition!) via prepare_namespace/pivot_root, unless ramdisk_exec `/init` exists -> kernel executes /init INSIDE INITRAMFS!
# CRITICAL: kernel ALWAYS executes /init from initramfs if /init exists in initramfs, IGNORING root= (unless we remove /init from embedded initramfs or set init= and INITRAMFS empty)!
# So for physical disk boot, we MUST build kernel WITHOUT embedded initramfs (INITRAMFS_SOURCE="") so kernel mounts root=PARTLABEL=linux directly and runs /sbin/init!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', ''], cwd=W, env=env, check=True)

with (W_out/'build-ufs-disk.log').open('w') as log:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=log, stderr=s.STDOUT, timeout=3600)
print('Kernel build (no initramfs, UFS enabled) rc', r.returncode)
assert r.returncode == 0

img = (W/'arch/arm64/boot/Image').read_bytes()
dst_img = W_out/'Image-disk-pure'
dst_img.write_bytes(img)
print('Pure physical-disk kernel Image built:', dst_img, 'bytes=', len(img))
