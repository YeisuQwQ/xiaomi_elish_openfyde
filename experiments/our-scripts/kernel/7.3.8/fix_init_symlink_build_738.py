from pathlib import Path
import subprocess as s, os, gzip, struct, time

D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')

# 1. Unpack mesa.cpio.gz preserving ALL entries and permissions
raw = gzip.decompress((D/'mesa.cpio.gz').read_bytes())
pos = 0
entries = []
while pos < len(raw) and raw[pos:pos+6] == b'070701':
    hdr = raw[pos:pos+110].decode()
    mode = int(hdr[14:22], 16)
    fsize = int(hdr[54:62], 16)
    nsize = int(hdr[94:102], 16)
    name = raw[pos+110:pos+110+nsize-1].decode()
    pos += 110 + nsize
    pos = (pos + 3) & ~3
    data = raw[pos:pos+fsize]
    pos += fsize
    pos = (pos + 3) & ~3
    if name == 'TRAILER!!!':
        break
    entries.append([name, mode, data])

name_map = {name: (mode, data) for name, mode, data in entries}
print('Original /init content repr:', repr(name_map['init'][1]))
print('sbin/init size:', len(name_map['sbin/init'][1]))

sbin_init_data = name_map['sbin/init'][1]
for e in entries:
    if e[0] == 'init':
        e[2] = sbin_init_data
        e[1] = 0o100755
entries.append(['elish04-no-disk-root', 0o100755, sbin_init_data])

# Pack new cpio.gz cleanly
out = bytearray()
ino = 1
for name, mode, data in entries:
    nb = name.encode() + b'\x00'
    nlinks = 2 if (mode & 0o170000) == 0o040000 else 1
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{nlinks:08x}' + f'{0:08x}' +
           f'{len(data):08x}' + f'{0:08x}'*3 + f'{0:08x}' + f'{0:08x}' + f'{len(nb):08x}' + f'{0:08x}').encode()
    out.extend(hdr + nb)
    while len(out) % 4: out.append(0)
    out.extend(data)
    while len(out) % 4: out.append(0)
    ino += 1
nb = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*8 + f'{0:08x}' + '0'*16 + f'{1:08x}' + '0'*16 + '0'*8 + f'{len(nb):08x}' + '0'*8).encode() + nb)
# Fix TRAILER header field positions cleanly:
out = out[:-(110 + 16 + 1) + 0] if False else out
# Rebuild clean trailer without padding math mistakes:
# Simpler: build all entries including TRAILER via one loop with exact fields:
out = bytearray()
ino = 1
all_ents = entries + [['TRAILER!!!', 0o100644, b'']]
for name, mode, data in all_ents:
    nb = name.encode() + b'\x00'
    nlinks = 2 if (mode & 0o170000) == 0o040000 else 1
    hdr_hex = ('070701'
               f'{ino:08x}'      # ino
               f'{mode:08x}'     # mode
               f'{0:08x}'        # uid
               f'{0:08x}'        # gid
               f'{nlinks:08x}'   # nlink
               f'{0:08x}'        # mtime
               f'{len(data):08x}'# filesize
               f'{0:08x}'        # devmajor
               f'{0:08x}'        # devminor
               f'{0:08x}'        # rdevmajor
               f'{0:08x}'        # rdevminor
               f'{len(nb):08x}'  # namesize
               f'{0:08x}')       # check
    assert len(hdr_hex) == 110
    out.extend(hdr_hex.encode('ascii') + nb)
    while len(out) % 4: out.append(0)
    out.extend(data)
    while len(out) % 4: out.append(0)
    ino += 1
out.extend(b'\x00' * 512)

new_gz = gzip.compress(bytes(out), compresslevel=6, mtime=0)
gz_path = Path('/home/yeisu/mesa_fixed_init_738.cpio.gz')
gz_path.write_bytes(new_gz)
print('Fixed initramfs gz size:', len(new_gz))

# 2. Rebuild kernel with this fixed initramfs (standard upstream initramfs_data.S restored, clean make will build it in 30s!)
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
s.run(scfg + ['--set-str', 'INITRAMFS_SOURCE', str(gz_path), '--enable', 'INITRAMFS_FORCE', '--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', cmdline], cwd=SRC, env=env, check=True)
s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', 'olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)

# Remove usr built artifacts so make uses restored upstream initramfs_data.S and compiles fresh from gz_path:
for p in [SRC/'usr/initramfs_data.o', SRC/'usr/initramfs_inc_data', SRC/'usr/built-in.a', SRC/'usr/.initramfs_inc_data.cmd', SRC/'usr/.initramfs_data.o.cmd']:
    if p.exists(): p.unlink()

t0 = time.time()
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=900)
print(f'Image build rc={r.returncode} in {time.time()-t0:.1f}s')
if r.returncode != 0:
    print(r.stdout[-1500:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
assert new_gz in kimg, 'fixed initramfs gz not embedded in Image!'
assert kimg[56:60] == b'ARMd'
print('Verified fixed initramfs embedded! Image size:', len(kimg))

# Pack v3 boot image with mkbootimg (non-empty external ramdisk too so ABL accepts)
import sys
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mk738fixedram'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kimg)
(rf := work/'r').write_bytes(new_gz)
out_p = D/'fydeos-7.3.8-RAM-WORKING.img'
r = s.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', '12.0.0', '--os_patch_level', '2023-01', '--cmdline', cmdline, '-o', str(out_p)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed fydeos-7.3.8-RAM-WORKING.img size:', out_p.stat().st_size)
