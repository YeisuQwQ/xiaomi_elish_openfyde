from pathlib import Path
import struct, subprocess as s, shutil, tarfile

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
d = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')
kimg = (SRC/'arch/arm64/boot/Image').read_bytes()

good = (d/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmdline = b'root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect\x00'
hdr[44:] = cmdline + b'\x00' * (1536 - len(cmdline))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))

align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out = align(bytes(hdr)) + align(kimg) + align(ramdisk)
out_p = d/'fydeos-7.3.8-DISK-FINAL-boot.img'
out_p.write_bytes(out)
print('Packed final disk boot image:', out_p, out_p.stat().st_size)

mod_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738')
mod_out.mkdir(parents=True, exist_ok=True)
import os
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
KREL = s.run(['make', '-s', 'ARCH=arm64', 'kernelrelease'], cwd=SRC, env=env, capture_output=True, text=True).stdout.strip()
print('KREL =', KREL)

inst_dir = Path('/tmp/k738-mods-install')
if inst_dir.exists():
    shutil.rmtree(inst_dir)
s.run(['make', 'ARCH=arm64', 'INSTALL_MOD_PATH=' + str(inst_dir), 'modules_install'], cwd=SRC, env=env, check=True, capture_output=True, timeout=300)
tar_out = mod_out/'modules-738.tar.gz'
with tarfile.open(tar_out, 'w:gz') as tf:
    tf.add(inst_dir/'lib/modules'/KREL, arcname=f'lib/modules/{KREL}')
print('Saved modules archive:', tar_out, tar_out.stat().st_size)
