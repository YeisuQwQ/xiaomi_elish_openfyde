import tarfile, subprocess as s, os, struct, time
from pathlib import Path

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
t = tarfile.open('/mnt/e/AI2/linux-elish-7.3.8.tar')
m = t.extractfile('linux-elish-7.3.8/usr/initramfs_data.S')
orig_s = m.read()
(SRC/'usr/initramfs_data.S').write_bytes(orig_s)
print('Restored original initramfs_data.S:\n' + orig_s.decode())

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

for p in [SRC/'usr/initramfs_data.o', SRC/'usr/initramfs_inc_data', SRC/'usr/built-in.a', SRC/'usr/.initramfs_inc_data.cmd', SRC/'usr/.initramfs_data.o.cmd']:
    if p.exists(): p.unlink()

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=900)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

fresh_gz = Path('/home/yeisu/mesa_ram_env_738.cpio.gz')
kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
print('Image size:', len(kimg), 'contains mesa gz?', fresh_gz.read_bytes() in kimg, 'magic:', kimg[56:60])
assert fresh_gz.read_bytes() in kimg, 'mesa gz not embedded!'

D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (D/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = D/'fydeos-7.3.8-RAM-DEBUG-ENV.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed 7.3.8 RAM debug env image:', out_p, out_p.stat().st_size)
