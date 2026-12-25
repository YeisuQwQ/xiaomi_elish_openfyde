from pathlib import Path
import shutil, gzip, os, subprocess as s, sys

idir = Path('/home/yeisu/writer_rd_embed')
shutil.copyfile('/home/yeisu/hrd/init', idir/'init')
os.chmod(idir/'init', 0o755)

out = bytearray(); ino = 1
for p in sorted(idir.rglob('*')):
    rel = str(p.relative_to(idir))
    if p.is_dir(): mode=0o040755; data=b''
    elif p.is_symlink(): mode=0o120777; data=os.readlink(p).encode()
    else: mode=0o100755; data=p.read_bytes()
    nb = rel.encode() + b'\x00'
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + '0'*16 + f'{len(data):08x}' + '0'*24 + f'{len(nb):08x}' + '0'*8).encode()
    out.extend(hdr + nb)
    while len(out)%4: out.append(0)
    out.extend(data)
    while len(out)%4: out.append(0)
    ino += 1
nb = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*32 + f'{0:08x}' + '0'*16 + f'{len(nb):08x}' + '0'*8).encode() + nb)
while len(out)%4: out.append(0)
out.extend(b'\x00'*512)
gz = gzip.compress(bytes(out), compresslevel=6, mtime=0)
gz_path = Path('/home/yeisu/writer_embed_v2.cpio.gz')
gz_path.write_bytes(gz)

W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT','KBUILD_SRC','ARCH','KCONFIG_CONFIG','MAKEFLAGS','LOCALVERSION'): env.pop(k, None)

# Point config INITRAMFS_SOURCE to a BRAND NEW file path so kernel build never reuses cached cpio.gz!
s.run([str(W/'scripts/config'), '--file', str(W/'.config'), '--set-str', 'INITRAMFS_SOURCE', str(gz_path)], cwd=W, env=env, check=True)
args = ['make','ARCH=arm64','LLVM=1','CROSS_COMPILE=aarch64-linux-gnu-','RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=W, env=env, check=True)
for o in list(W.rglob('usr/initramfs_data.*')) + list(W.rglob('usr/built-in.a')) + list(W.rglob('usr/initramfs_inc_data')):
    if o.is_file(): o.unlink(missing_ok=True)
s.run(args + ['usr/initramfs_data.o'], cwd=W, env=env, check=True, capture_output=True, timeout=120)

with open('/home/yeisu/writer-embed2.log','w') as lg:
    r = s.run(args + ['-j8', 'Image'], cwd=W, env=env, stdin=s.DEVNULL, stdout=lg, stderr=s.STDOUT, timeout=900)
print('rebuild rc', r.returncode)
img = (W/'arch/arm64/boot/Image').read_bytes()
print('new gz inside Image?', gz in img, 'old mesa gz still in Image?', Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/mesa.cpio.gz').read_bytes() in img)
assert gz in img

sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkembedw2'); work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(img); (rf := work/'r').write_bytes(gz)
out_boot = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/embedded-writer-boot.img')
cmdline_full = 'root=/dev/ram0 rw rdinit=/init init=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off clk_ignore_unused pd_ignore_unused'
s.run(['python3','-B',str(STOCK_MKBOOTIMG),'--header_version','3','--kernel',str(w),'--ramdisk',str(rf),'--os_version','16.4.0','--os_patch_level','2026-04','--cmdline',cmdline_full,'-o',str(out_boot)], check=True)
print('Rebuilt embedded writer boot OK:', out_boot.stat().st_size)
