from pathlib import Path
import subprocess as s, struct, gzip, sys, os, hashlib

SRC = Path('/home/user/k738/linux-elish-7.3.8')
D = Path('/tmp/elish-build/elish-r150-cable/ramos-hw')

# Start from proven hybrid.dtb (real memory reg, verified panel timings, verified touch & DRM!)
hyb = Path('/home/user/hybrid-738-merge.dtb')
shutil.copyfile(D/'hybrid.dtb', hyb) if False else s.run(['cp', str(D/'hybrid.dtb'), str(hyb)], check=True)

# Apply official UFS voltages from 7.3.8 csot DTB into hybrid.dtb!
# Official 7.3.8 has phandles 0x78/0x79/0x7a which do NOT match hybrid.dtb regulator phandles!
# So instead of copying raw phandle integers, find regulator nodes in hybrid.dtb by their reg name or label!
dts_h = s.run(['dtc', '-I', 'dtb', '-O', 'dts', str(hyb)], capture_output=True, text=True).stdout
# Check existing vcc-supply phandle in hybrid.dtb and whether regulator nodes exist with those phandles in hybrid.dtb:
import re
i = dts_h.find('ufshc@1d84000')
seg = dts_h[i:i+1200]
print('Current hybrid UFS supplies:\n', '\n'.join(l.strip() for l in seg.splitlines() if 'supply' in l or 'microamp' in l or 'status' in l))

# Check if those phandles exist as regulator nodes in hybrid.dtb (find node containing 'phandle = <0x78>;'):
for ph in ['0x78', '0x79', '0x7a']:
    # Find node block containing phandle = <0xXX>;
    m = re.search(r'([\w@,._+-]+)\s*\{[^{}]*phandle\s*=\s*<' + ph + r'>;[^{}]*\}', dts_h)
    if m:
        blk = m.group(0)
        reg_name = re.search(r'regulator-name\s*=\s*"([^"]+)"', blk)
        reg_min = re.search(r'regulator-min-microvolt\s*=\s*<([^>]+)>', blk)
        reg_stat = re.search(r'status\s*=\s*"([^"]+)"', blk)
        print(f'phandle {ph} belongs to node {m.group(1)} name={reg_name.group(1) if reg_name else "?"} volt={reg_min.group(1) if reg_min else "?"} status={reg_stat.group(1) if reg_stat else "default-ok"}')
    else:
        print(f'phandle {ph} NOT FOUND in hybrid.dtb! (dangling supply!)')

# USB: set USB peripheral on Type-C node and disable super-speed USB3 phy usage so link never drops due to SS suspend!
# In hybrid.dtb, node /soc@0/usb@a6f8800/usb@a600000 was dr_mode=peripheral. Set maximum-speed="high-speed" and keep usb2 phy only if phys exists:
usb_node = '/soc@0/usb@a6f8800/usb@a600000'
s.run(['fdtput', '-ts', str(hyb), usb_node, 'dr_mode', 'peripheral'], check=True)
s.run(['fdtput', '-ts', str(hyb), usb_node, 'maximum-speed', 'high-speed'], check=True)

# Ensure UFS controller and phy status = okay
s.run(['fdtput', '-ts', str(hyb), '/soc@0/ufshc@1d84000', 'status', 'okay'], check=True)
s.run(['fdtput', '-ts', str(hyb), '/soc@0/phy@1d87000', 'status', 'okay'], check=True)

# Build Image.gz and concatenate with DTB (v0 format, NO padding, exactly like make-bootimg.py!)
img_gz = SRC/'arch/arm64/boot/Image.gz'
if not img_gz.exists():
    s.run(['gzip', '-c', str(SRC/'arch/arm64/boot/Image')], stdout=img_gz.open('wb'), check=True)
else:
    s.run(['gzip', '-c', str(SRC/'arch/arm64/boot/Image')], stdout=img_gz.open('wb'), check=True)

k_and_dtb = img_gz.read_bytes() + hyb.read_bytes()
print(f'kernel Image.gz size={len(img_gz.read_bytes())}, dtb size={len(hyb.read_bytes())}, combined={len(k_and_dtb)}')

# Also create a minimal early initramfs that:
# 1) mounts real /dev/sda36 (or PARTLABEL=linux) ext4 as new root
# 2) switch_root into /sbin/init with quiet env
# Why use initramfs switch_root instead of direct root= kernel mount?
# Because kernel root= mount can hang if init=/sbin/init runs on raw root without devtmpfs/cgroup state!
# With a tiny initramfs switch_root script, we can mount /dev/sda36 rw explicitly, set console, and run switch_root!
# Check if rootfs /sbin/init (Upstart) expects devtmpfs/cgroup mounted: Upstart mounts /proc /sys /dev itself via pre-start? In ChromeOS initramfs (chromeos-init), there is an initramfs script that mounts root and switch_root!
# Use proven kernel root= direct mount WITHOUT initramfs ramdisk (ramdisk_size=0), with CONFIG_CMDLINE="" (not forced!) and external cmdline set to:
# root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect
# And build v0 header with cmdline embedded in header (ABL uses header cmdline unless it overrides; earlier panic log showed kernel cmdline from .config when CONFIG_CMDLINE_FORCE=y, now CMDLINE_FORCE=n so bootloader cmdline is used!).

# Let's write BOTH v0 and v3 boot packages to test whichever ABL accepts cleanly! Start with v0 (same as ArchLinuxARM project's make-bootimg.py).
cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect systemd.gpt_auto=no'

HEADER_FMT = '<8s10I16s512s32s1024s'
page_size = 4096
kernel_addr = 0x00008000
ramdisk_addr = 0x01000000
second_addr = 0x0
tags_addr = 0x00000100
os_version = (16 << 11) | (4 << 7) | 0
ramdisk = b''
header = struct.pack(HEADER_FMT, b'ANDROID!', len(k_and_dtb), kernel_addr, len(ramdisk), ramdisk_addr,
                     0, 0, tags_addr, page_size, 0, os_version, b'', cmdline.encode(), hashlib.sha1(k_and_dtb).digest(), b'')
import hashlib
header = struct.pack(HEADER_FMT, b'ANDROID!', len(k_and_dtb), kernel_addr, len(ramdisk), ramdisk_addr,
                     0, 0, tags_addr, page_size, 0, os_version, b'', cmdline.encode(), hashlib.sha1(k_and_dtb + ramdisk).digest(), b'')
align = lambda b: b + b'\x00' * ((page_size - len(b) % page_size) % page_size)
v0_img = align(header) + align(k_and_dtb)
out_v0 = D/'fydeos-7.3.8-disk-boot-v0.img'
out_v0.write_bytes(v0_img)
print('Wrote v0 boot image:', out_v0, out_v0.stat().st_size)

# Also pack v3 version with mkbootimg (header_version=3) in case ABL on Xiaomi requires v3 for `fastboot boot`!
out_v3 = D/'fydeos-7.3.8-disk-boot-v3.img'
sys.path.insert(0, '/tmp/elish-build')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mk738v3'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes((SRC/'arch/arm64/boot/Image').read_bytes())
(rf := work/'r').write_bytes(b'')
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', '16.4.0', '--os_patch_level', '2026-04', '--cmdline', cmdline, '-o', str(out_v3)], capture_output=True, text=True)
print('v3 packed:', r.returncode, out_v3.stat().st_size if out_v3.exists() else r.stderr)
