from pathlib import Path
import subprocess as s, os, struct, time

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
# Kill any orphaned make/clang children from timed-out make
s.run(['pkill', '-9', 'make'], capture_output=True)
time.sleep(1)

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

t0 = time.time()
with open('/home/yeisu/k738-link2.log', 'w') as lg:
    r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=1800)
print(f'Image link build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    lines = Path('/home/yeisu/k738-link2.log').read_text().splitlines()
    print('\n'.join([l for l in lines if 'error' in l.lower()][:20]))
    print('Tail:', '\n'.join(lines[-15:]))
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
print('Image size:', len(kimg), 'magic:', kimg[56:60])
assert kimg[56:60] == b'ARMd'

d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = 'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect'
cmdline_b = cmdline.encode() + b'\x00'
hdr[44:] = cmdline_b + b'\x00' * (1536 - len(cmdline_b))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = d/'fydeos-7.3.8-PACFIX-DISK-BOOT.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed PAC-fixed disk boot image:', out_p, out_p.stat().st_size)
