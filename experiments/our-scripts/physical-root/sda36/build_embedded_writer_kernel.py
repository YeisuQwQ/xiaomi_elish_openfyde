from pathlib import Path
import subprocess, gzip, sys, os, shutil

# 1. Extract proven embedded initramfs mesa.cpio.gz into persistent directory (keep all firmware files!)
idir = Path('/home/yeisu/writer_rd_embed')
if idir.exists():
    shutil.rmtree(idir)
idir.mkdir(parents=True)

orig_gz = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/mesa.cpio.gz').read_bytes()
orig_cpio = gzip.decompress(orig_gz)
# Unpack cpio newc manually
pos = 0
while pos < len(orig_cpio):
    if orig_cpio[pos:pos+6] != b'070701':
        break
    hdr = orig_cpio[pos:pos+110].decode()
    fsize = int(hdr[54:62], 16)
    nsize = int(hdr[94:102], 16)
    mode = int(hdr[14:22], 16)
    name = orig_cpio[pos+110:pos+110+nsize-1].decode()
    pos += 110 + nsize
    pos = (pos + 3) & ~3
    data = orig_cpio[pos:pos+fsize]
    pos += fsize
    pos = (pos + 3) & ~3
    if name == 'TRAILER!!!':
        break
    if name.startswith('/'):
        name = name[1:]
    p = idir/name
    if (mode & 0o170000) == 0o040000:
        p.mkdir(parents=True, exist_ok=True)
    elif (mode & 0o170000) == 0o120000:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists(): p.unlink()
        p.symlink_to(data.decode())
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        os.chmod(p, mode & 0o777)

print('Extracted files count:', len(list(idir.rglob('*'))))
# Save original /elish04-no-disk-root as /orig_ram_boot just in case
orig_main = idir/'elish04-no-disk-root'
print('orig main size:', orig_main.stat().st_size if orig_main.exists() else 'none')

# Copy our compiled http_writer binary as /elish04-no-disk-root (kernel fixed init path!)
shutil.copyfile('/home/yeisu/hrd/init', idir/'elish04-no-disk-root')
os.chmod(idir/'elish04-no-disk-root', 0o755)

# Put 3 UFS modules inside /lib/modules
mdir = idir/'lib/modules'
mdir.mkdir(parents=True, exist_ok=True)
for ko in Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules').glob('*.ko'):
    shutil.copyfile(ko, mdir/ko.name)

# Pack cpio newc
out = bytearray()
ino = 1
for p in sorted(idir.rglob('*')):
    rel = str(p.relative_to(idir))
    st = p.lstat()
    if p.is_dir():
        mode = 0o040755; data = b''
    elif p.is_symlink():
        mode = 0o120777; data = os.readlink(p).encode()
    else:
        mode = 0o100755; data = p.read_bytes()
    nb = rel.encode() + b'\x00'
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' +
           f'{len(data):08x}' + f'{0:08x}'*3 + f'{0:08x}' + f'{0:08x}' + f'{len(nb):08x}' + f'{0:08x}').encode()
    out.extend(hdr + nb)
    while len(out) % 4: out.append(0)
    out.extend(data)
    while len(out) % 4: out.append(0)
    ino += 1
nb = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*32 + f'{0:08x}' + '0'*16 + f'{len(nb):08x}' + '0'*8).encode() + nb)
while len(out) % 4: out.append(0)
out.extend(b'\x00' * 512)

new_cpio_gz = Path('/home/yeisu/writer_embed.cpio.gz')
new_cpio_gz.write_bytes(gzip.compress(bytes(out), compresslevel=6, mtime=0))
print('new embedded initramfs gz size:', new_cpio_gz.stat().st_size)

# Build kernel with INITRAMFS_SOURCE=new_cpio_gz, CMDLINE_FORCE=y, and explicit init=/elish04-no-disk-root
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)

cmdline_full = 'root=/dev/ram0 rw rdinit=/elish04-no-disk-root init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off clk_ignore_unused pd_ignore_unused'
subprocess.run([str(W/'scripts/config'), '--file', str(W/'.config'),
                '--enable', 'CMDLINE_FORCE', '--enable', 'INITRAMFS_FORCE',
                '--set-str', 'INITRAMFS_SOURCE', str(new_cpio_gz),
                '--set-str', 'CMDLINE', cmdline_full], cwd=W, env=env, check=True)

args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
subprocess.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
print('INITRAMFS_FORCE / CMDLINE_FORCE confirmed in .config')

with Path('/home/yeisu/writer-embed-kernel.log').open('w') as log:
    r = subprocess.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=900)
assert r.returncode == 0, 'kernel build failed'

img = (W/'arch/arm64/boot/Image').read_bytes()
assert new_cpio_gz.read_bytes() in img, 'embedded initramfs NOT found in Image!'
print('Embedded initramfs verified INSIDE Image! Image size:', len(img))

out_boot = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/embedded-writer-boot.img')
# Use manual header pack matching proven working ramos image header layout
header = struct.pack('<8s9I1536s', b'ANDROID!', len(img), 0, 0, 1580, 0, 0, 0, 0, 3, cmdline_full.encode()) if False else None
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkembedw')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img)
(rf := work/'r').write_bytes(new_cpio_gz.read_bytes())
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
r = subprocess.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', cmdline_full, '-o', str(out_boot)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('Packed embedded-writer-boot.img:', out_boot, out_boot.stat().st_size)
