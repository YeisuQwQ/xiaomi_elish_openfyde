from pathlib import Path
import struct, subprocess as s, hashlib, json

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
raw_img = (d/'Image-hardware').read_bytes()

# Find current builtin cmdline string inside kernel Image
old_cmd = b'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root'
idx = raw_img.find(old_cmd)
print('found builtin cmdline at offset:', idx)
if idx < 0:
    raise SystemExit('builtin cmdline not found')

# Find null terminator after it
end = raw_img.find(b'\x00', idx)
cur_len = end - idx
print('current cmdline:', raw_img[idx:end].decode())
print('allocated length before null:', cur_len)

# New cmdline for physical partition boot:
# root=PARTLABEL=linux rw rootwait init=/sbin/init
# console=tty0 loglevel=3 quiet acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect
# (panic=0 prevents panic loops; no init=/elish04-no-disk-root so kernel directly mounts /sbin/init from physical linux partition!)
new_cmd_str = 'root=PARTLABEL=linux rw rootwait init=/sbin/init console=tty0 loglevel=3 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
new_cmd = new_cmd_str.encode()
assert len(new_cmd) <= cur_len, f'new cmd too long ({len(new_cmd)} > {cur_len})'

# Pad with spaces? Kernel strips trailing spaces or keeps them fine; safer pad with spaces then null terminator (keep same end offset!)
padded = new_cmd + b' ' * (cur_len - len(new_cmd)) + b'\x00'
assert len(padded) == cur_len + 1

patched = bytearray(raw_img)
patched[idx:end+1] = padded
patched_path = d/'Image-disk-hardware'
patched_path.write_bytes(patched)
print('saved Image-disk-hardware, sha=', hashlib.sha256(patched).hexdigest())

# Pack into Android boot image v3 using stock mkbootimg (same header_version=3, os_version, page size)
import sys
sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_cable_build as c

out_img = d/'elish04-disk-linux-TEMP-BOOT.img'
header = struct.pack('<8s9I1536s', b'ANDROID!', len(patched), 0, 503318076, 1580, 0, 0, 0, 0, 3, new_cmd_str.encode())
align = lambda x: x + bytes(-len(x) % 4096)
with out_img.open('wb') as f:
    f.write(align(header))
    f.write(align(bytes(patched)))
    # No external ramdisk in v3 header (kernel already embeds mini initramfs mesa.cpio.gz, and kernel with root=PARTLABEL=linux uses rootfs directly when no external initrd present; embedded initramfs /init is NOT run because kernel only uses initramfs /init if root= is not specified OR rdinit= given! With root=PARTLABEL=linux and no rdinit=, kernel unpacks initramfs into rootfs then mounts real root device over it and runs /sbin/init from real root!)
print('Packed raw v3 boot image to', out_img, 'size', out_img.stat().st_size)

# Verify with stock mkbootimg python tool
from elish04_cable_verify import STOCK_MKBOOTIMG, boot_parts
work = Path('/tmp/mkdiskboot')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(bytes(patched))
(work/'r').write_bytes(b'')
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--cmdline', new_cmd_str, '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}', '-o', str(work/'a.img')], capture_output=True, text=True)
print('mkbootimg stock rc', r.returncode, r.stderr[:300])
if (work/'a.img').exists():
    out_img.write_bytes((work/'a.img').read_bytes())
    print('replaced with stock mkbootimg output, size=', out_img.stat().st_size)
