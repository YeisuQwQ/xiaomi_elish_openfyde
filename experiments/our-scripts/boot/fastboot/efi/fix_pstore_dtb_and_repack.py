from pathlib import Path
import subprocess as s, os, struct, gzip

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
D = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw')

# 1. Inspect embedded initramfs inside current Image to see if /init is actually inside!
# Find the gzip header matching fresh_gz in Image and decompress:
kimg_old = (SRC/'arch/arm64/boot/Image').read_bytes()
mesa_gz = (D/'mesa.cpio.gz').read_bytes()
idx = kimg_old.find(mesa_gz)
print('mesa gz found in Image at offset:', idx)
if idx >= 0:
    # Decompress cpio and list entries
    dec = gzip.decompress(mesa_gz)
    pos = 0
    entries = []
    while pos < len(dec) and dec[pos:pos+6] == b'070701':
        hdr = dec[pos:pos+110].decode()
        fsize = int(hdr[54:62], 16)
        nsize = int(hdr[94:102], 16)
        name = dec[pos+110:pos+110+nsize-1].decode()
        pos += 110 + nsize
        pos = (pos + 3) & ~3
        data = dec[pos:pos+fsize]
        pos += fsize
        pos = (pos + 3) & ~3
        entries.append((name, len(data)))
    print('Embedded cpio entries:', entries)

# 2. Fix DTB ramoops compatible property so pstore driver saves ALL kernel logs to persistent memory!
hyb = Path('/home/yeisu/hybrid-738-final.dtb')
# Check reserved-memory nodes for ramoops@b0000000
nodes = s.run(['fdtget', '-l', str(hyb), '/reserved-memory'], capture_output=True, text=True).stdout.splitlines()
print('reserved-memory nodes:', nodes)
ram_node = '/reserved-memory/ramoops@b0000000'
# Check its reg and compatible:
props = s.run(['fdtget', '-p', str(hyb), ram_node], capture_output=True, text=True).stdout.split()
print('ramoops node props:', props)
# Set compatible = "ramoops" and ensure record-size / console-size so it records both console and pmsg!
if 'compatible' not in props:
    s.run(['fdtput', '-ts', str(hyb), ram_node, 'compatible', 'ramoops'], check=True)
# Ensure ramoops has record-size=0x10000 (64KB), console-size=0x100000 (1MB), ftrace-size=0x0, pmsg-size=0x20000 (128KB) - 4MB total region fits 1.3MB easily
s.run(['fdtput', '-t', 'x', str(hyb), ram_node, 'record-size', '0x10000'], check=True)
s.run(['fdtput', '-t', 'x', str(hyb), ram_node, 'console-size', '0x100000'], check=True)
s.run(['fdtput', '-t', 'x', str(hyb), ram_node, 'pmsg-size', '0x20000'], check=True)
s.run(['fdtput', '-t', 'x', str(hyb), ram_node, 'ecc-size', '0x0'], check=True)
print('ramoops compatible now:', s.run(['fdtget', '-ts', str(hyb), ram_node, 'compatible'], capture_output=True, text=True).stdout.strip())

# Also disable CONFIG_PSTORE_CONSOLE? Keep PSTORE enabled: check kernel config PSTORE_RAM!
cfg = (SRC/'.config').read_text()
print('PSTORE config:', [l for l in cfg.splitlines() if 'PSTORE' in l or 'RAMOOPS' in l])

# Copy new DTB to elish-embed.dtb and force elish_dtb.S reassembly & relink (incremental 15s!)
shutil.copyfile(hyb, SRC/'arch/arm64/boot/dts/qcom/elish-embed.dtb') if False else __import__('shutil').copyfile(hyb, SRC/'arch/arm64/boot/dts/qcom/elish-embed.dtb')
os.utime(SRC/'arch/arm64/boot/dts/qcom/elish-embed.dtb', None)
os.utime(SRC/'arch/arm64/kernel/elish_dtb.S', None)
for p in [SRC/'arch/arm64/kernel/elish_dtb.o', SRC/'arch/arm64/kernel/built-in.a', SRC/'vmlinux']:
    if p.exists(): p.unlink()

env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
r = s.run(['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', '-j8', 'Image'], cwd=SRC, env=env, capture_output=True, text=True, timeout=600)
print('Relink rc:', r.returncode)
if r.returncode != 0:
    print(r.stdout[-1000:], r.stderr[-500:])
    raise SystemExit(1)

kimg = (SRC/'arch/arm64/boot/Image').read_bytes()
assert hyb.read_bytes() in kimg

# Pack with exact good v3 header and cmdline matching mesa.cpio.gz
cmdline = 'root=/dev/ram0 rootfstype=ramfs ro rdinit=/init init=/elish04-no-disk-root console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off panic=0 clk_ignore_unused pd_ignore_unused raid=noautodetect'
good = (D/'elish04-ramos-noreboot-TEMP-ONLY.img').read_bytes()
hdr = bytearray(good[:1580])
cmd_b = cmdline.encode() + b'\x00'
hdr[44:] = cmd_b + b'\x00' * (1536 - len(cmd_b))
ramdisk = good[43118592:43118592+515650]
struct.pack_into('<I', hdr, 8, len(kimg))
struct.pack_into('<I', hdr, 12, len(ramdisk))
align = lambda b: b + b'\x00' * ((-len(b)) % 4096)
out_p = D/'fydeos-7.3.8-RAM-PSTORE-boot.img'
out_p.write_bytes(align(bytes(hdr)) + align(kimg) + align(ramdisk))
print('Packed pstore-enabled RAM boot image:', out_p, out_p.stat().st_size)
