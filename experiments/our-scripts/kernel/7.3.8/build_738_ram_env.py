from pathlib import Path
import subprocess as s, os, struct, time

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

# Embed proven original mesa.cpio.gz (which has /init -> RNDIS + HTTP RAM download -> full FydeOS desktop on RAM with SSH!)
# Note: mesa.cpio.gz's /init contains init=/elish04-no-disk-root logic -> pass exact original CMDLINE of 7.3.0 working ram image!
cmdline = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
mesa_gz = D/'mesa.cpio.gz'
assert mesa_gz.exists()

# Fresh copy of mesa.cpio.gz so kernel Makefile rebuilds initramfs_inc_data cleanly
fresh_gz = Path('/home/yeisu/mesa_ram_env_738.cpio.gz')
fresh_gz.write_bytes(mesa_gz.read_bytes())

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
s.run(scfg + ['--enable', 'INITRAMFS_FORCE', '--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', cmdline, '--set-str', 'INITRAMFS_SOURCE', str(fresh_gz)], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)

# Delete usr initramfs build artifacts so make builds from fresh_gz normally using default S file!
for p in [SRC/'usr/initramfs_data.o', SRC/'usr/initramfs_inc_data', SRC/'usr/built-in.a', SRC/'usr/.initramfs_inc_data.cmd', SRC/'usr/.initramfs_data.o.cmd', SRC/'usr/initramfs_data.S']:
    if p.exists(): p.unlink()

# Restore default upstream initramfs_data.S (contains .incbin and __initramfs_size is auto-computed by linker script when using standard symbol!)
# Check how __initramfs_size is defined in kernel's own Makefile: it is defined in vmlinux.lds.h or initramfs_data.S?
r_grep = s.run(['grep', '-rn', '__initramfs_size', str(SRC/'usr'), str(SRC/'include')], capture_output=True, text=True)
print('Search __initramfs_size in usr/include:\n', r_grep.stdout)

# Since kernel linker script doesn't define __initramfs_size automatically (we saw earlier undefined symbol), write clean .S with .quad end-start in .data section:
# Build default cpio manually into initramfs_inc_data then assemble our custom .S directly with clang!
(SRC/'usr/initramfs_inc_data').write_bytes(fresh_gz.read_bytes())
(SRC/'usr/initramfs_data.S').write_text('\n'.join([
    '.section .init.ramfs,"a"',
    '.balign 4',
    '__initramfs_start:',
    '.incbin "usr/initramfs_inc_data"',
    '.balign 4',
    '__initramfs_end:',
    '.section .init.data,"aw"',
    '.balign 8',
    '.globl __initramfs_size',
    '__initramfs_size:',
    '.quad __initramfs_end - __initramfs_start',
    '.section .note.GNU-stack,"",%progbits',
    '',
]))
s.run(['clang', '--target=aarch64-linux-gnu', '-c', str(SRC/'usr/initramfs_data.S'), '-o', str(SRC/'usr/initramfs_data.o')], cwd=SRC/'usr', check=True)
# Mark all usr targets as up-to-date by running make modules_prepare? Prevent make from recompiling usr/initramfs_data.o by touching S AFTER inc_data so S is newer than inc_data and o is newer than S:
now = time.time()
os.utime(SRC/'usr/initramfs_inc_data', (now-30, now-30))
os.utime(SRC/'usr/initramfs_data.S', (now-20, now-20))
os.utime(SRC/'usr/initramfs_data.o', (now-10, now-10))

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=600)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
print('Image size:', len(kimg), 'contains mesa ramdisk gz?', fresh_gz.read_bytes() in kimg, 'magic:', kimg[56:60])
assert fresh_gz.read_bytes() in kimg, 'mesa gz not embedded in Image!'

# Pack with exact good v3 header
good = (D/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = D/'fydeos-7.3.8-RAM-DEBUG-ENV.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed 7.3.8 RAM debug environment boot image:', out_p, out_p.stat().st_size)
