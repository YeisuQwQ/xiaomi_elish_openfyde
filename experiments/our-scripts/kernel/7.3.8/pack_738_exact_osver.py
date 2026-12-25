from pathlib import Path
import struct

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
SRC_k = Path('/home/yeisu/k738/linux-elish-7.3.8/arch/arm64/boot/Image').read_bytes()
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()

# Extract exact v3 header template from good image (first 1580 bytes up to reserved field before cmdline at offset 44)
hdr = bytearray(good[:1580])
cmdline = b'root=PARTLABEL=linux rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect\x00'
assert len(cmdline) <= 1536
hdr[44:] = cmdline + b'\x00' * (1536 - len(cmdline))

ramdisk = good[43118592:43118592+515650]  # exact non-empty ramdisk from good image
k = SRC_k
ksize = len(k)
rsize = len(ramdisk)
struct.pack_into('<I', hdr, 8, ksize)
struct.pack_into('<I', hdr, 12, rsize)

align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out = align(bytes(hdr)) + align(k) + align(ramdisk)
out_p = d/'fydeos-7.3.8-exacthdr-disk-boot.img'
out_p.write_bytes(out)
print('os_version field =', struct.unpack_from('<I', hdr, 16)[0], 'header_version =', struct.unpack_from('<I', hdr, 40)[0])
print('Packed:', out_p, out_p.stat().st_size)
