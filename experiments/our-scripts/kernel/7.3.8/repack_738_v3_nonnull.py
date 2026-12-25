from pathlib import Path
import subprocess as s, sys, struct

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')

img_raw = (SRC/'arch/arm64/boot/Image').read_bytes()
print('kernel magic @56:', img_raw[56:60], 'size:', len(img_raw))
assert img_raw[56:60] == b'ARMd'

# Use proven non-empty ramdisk (the original 515KB mesa.cpio.gz, even though kernel will mount /dev/sda36 directly since no rdinit)
rd_orig = (D/'mesa.cpio.gz').read_bytes()

cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'

# Build header manually matching EXACT working elish04-ramos-noreboot-TEMP-ONLY.img header fields (os_version=503318076, header_version=3)
out_img = D/'fydeos-7.3.8-disk-boot-v3-fixed.img'
header = struct.pack('<8s9I1536s', b'ANDROID!', len(img_raw), len(rd_orig), 503318076, 1580, 0, 0, 0, 0, 3, cmdline.encode())
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_img.write_bytes(align(header) + align(img_raw) + align(rd_orig))
print('Packed v3 fixed (non-null ramdisk) image:', out_img, out_img.stat().st_size)
