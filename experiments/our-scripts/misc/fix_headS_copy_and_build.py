from pathlib import Path
import subprocess as s, os, struct

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')

# Fix preserve_boot_args in 7.3.8 head.S to COPY __elish_dtb into x21's original writable FDT buffer (exact 7.3.0 logic)
hs = SRC/'arch/arm64/kernel/head.S'
ht = hs.read_text()

old_block = '''SYM_CODE_START_LOCAL(preserve_boot_args)
	adr_l	x21, __elish_dtb		// x21=FDT (embedded elish mainline DTB)
'''
new_block = '''SYM_CODE_START_LOCAL(preserve_boot_args)
	mov	x21, x0				// x21=FDT (writable bootloader buffer)
	adr_l	x4, __elish_dtb
	ldr	w5, [x4, #4]
	rev	w5, w5
	mov	x6, x21
	mov	x7, x4
1:
	ldr	x8, [x7], #8
	str	x8, [x6], #8
	subs	x5, x5, #8
	b.hi	1b
	dmb	sy
'''
assert old_block in ht, 'patched block not found in head.S'
ht = ht.replace(old_block, new_block, 1)
hs.write_text(ht)
print('Fixed preserve_boot_args to copy __elish_dtb into writable buffer x21!')

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
r = s.run(args + ['-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=1200)
print('Image rebuild rc:', r.returncode)
if r.returncode != 0:
    print(r.stdout[-1500:], r.stderr[-1000:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
gz = Path('/home/yeisu/micro_738_initrd_v1.cpio.gz').read_bytes()
assert gz in kimg, 'micro initramfs missing from rebuilt Image'
assert kimg[56:60] == b'ARMd'
print('Rebuilt Image OK size:', len(kimg))

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline_b = b'root=/dev/ram0 rw rdinit=/init init=/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0\x00'
hdr[44:] = cmdline_b + b'\x00' * (1536 - len(cmdline_b))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-MICRO-FIXED-boot.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed fixed micro boot image:', out_p, out_p.stat().st_size)
