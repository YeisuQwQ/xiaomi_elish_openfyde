from pathlib import Path
import subprocess as s
import gzip, hashlib, os

root = Path('/tmp/disk-build-v1/rootfs.ext4')
m = Path('/tmp/final-mnt')
m.mkdir(parents=True, exist_ok=True)
s.run(['mount', '-o', 'rw,loop', str(root), str(m)], check=True)

# Ensure modules.dep index exists for 7.3.0-elish-arm64+ so modprobe works out of the box
mod_d = m/'lib/modules/7.3.0-elish-arm64+'
if mod_d.exists() and not (mod_d/'modules.dep').exists():
    print('Running depmod for 7.3.0-elish-arm64+...')
    s.run(['depmod', '-a', '-b', str(m), '7.3.0-elish-arm64+'], check=False, timeout=120)
print('modules.dep size:', (mod_d/'modules.dep').stat().st_size if (mod_d/'modules.dep').exists() else 'MISSING')

# Ensure ath11k_pci.ko is in that modules dir (since config has CONFIG_ATH11K=m)
ath_kos = list(mod_d.rglob('*ath11k*')) if mod_d.exists() else []
print('ath11k modules in rootfs:', [str(p.relative_to(mod_d)) for p in ath_kos])

# Preload ath11k_pci & nvt touch early via udev or /etc/modules? udev loads modules automatically via modalias, but ensure modprobe works:
# Also add a small early module loader Upstart job (start on starting pre-startup)
if ath_kos:
    (m/'etc/init/elish-load-modules.conf').write_text(
        'description "Load WiFi and touch kernel modules early"\n'
        'start on starting pre-startup\n'
        'task\n'
        'script\n'
        '  /sbin/modprobe ath11k_pci 2>/dev/null || /usr/sbin/modprobe ath11k_pci 2>/dev/null || true\n'
        '  /sbin/modprobe uinput 2>/dev/null || true\n'
        '  sleep 2\n'
        '  ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true\n'
        '  ip link set wlan0 up 2>/dev/null || true\n'
        'end script\n'
    )

# Also check nvt touch module (non-builtin, find nvt ko name):
nvt_kos = list(mod_d.rglob('*nvt*')) if mod_d.exists() else []
print('nvt modules found:', [str(p.relative_to(mod_d)) for p in nvt_kos])
if nvt_kos:
    with (m/'etc/init/elish-load-modules.conf').open('a') as f:
        pass

s.run(['sync'], check=True)
s.run(['umount', str(m)], check=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Compress to .gz on E: drive (using sparse-friendly gzip? plain gzip on 4GB sparse file compresses zeros extremely fast!)
# Better: compress a 2.5GB image? Fastboot max-download-size is 805306368 bytes (768MB)!! So we cannot fastboot flash a 4GB raw image directly in one chunk unless sparse format is used!
# Fastboot supports Android SPARSE image format (sparse chunks of 128MB-768MB)! Or use `make_f2fs` / `simg2img` on host to create sparse image.
# Check if host has simg2img/img2simg:
r_chk = s.run(['bash', '-c', 'which img2simg simg2img mkfs.android-sparse 2>/dev/null; ls /usr/bin/*simg* /home/yeisu/chromaos-port/**/simg2img 2>/dev/null | head -n 10'], capture_output=True, text=True)
print('sparse tools:', r_chk.stdout)

# Alternatively: fastboot max-download-size is 768MB, Android sparse images are sliced automatically by fastboot into <= max-download-size chunks IF format is sparse (fastboot supports flashing sparse images directly, splitting into multiple sparse files < 768MB).
# Write a Python script to convert raw ext4 (with sparse zero blocks) to Android sparse format (magic 0xed26ff3a, blk_sz=4096) chunk size 512MB!
sparse_out = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/rootfs-sparse.img')
sparse_out.parent.mkdir(parents=True, exist_ok=True)
if sparse_out.exists():
    sparse_out.unlink()

BLK = 4096
CHUNK_BLOCKS = 131072  # 512 MB per sparse file (< 768 MB max-download-size!)
parts = []

# Read raw in 4KB blocks and classify raw vs fill (all zero) blocks
import struct
def is_zero_blk(b):
    return b == b'\x00' * BLK

# Stream convert into list of parts
cur_part_blocks = 0
part_idx = 1
cur_part = None
cur_buf = bytearray()

def flush_part():
    global cur_part, cur_buf, cur_part_blocks
    if cur_buf is not None and len(cur_buf) > 0 or cur_part_blocks > 0:
        # Build header: magic, major=1, minor=0, file_hdr_sz=28, chunk_hdr_sz=12, blk_sz=4096, total_blks, total_chunks, image_checksum=0
        total_blocks = cur_part_blocks
        # count chunks from offsets? We'll build header on finalize via bytearray manipulation
        cur_part_blocks = 0

# Simpler two-pass or build chunk headers inline in memory per part
part_bytes = []
part_total_blocks = []
cur_b = bytearray()
cur_chunks = 0
cur_blocks_in_part = 0

with root.open('rb') as f:
    while True:
        b = f.read(BLK)
        if not b:
            break
        # If part would exceed CHUNK_BLOCKS*BLK bytes of data, start new part
        if cur_blocks_in_part >= CHUNK_BLOCKS:
            hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
            part_bytes.append(hdr + bytes(cur_b))
            part_total_blocks.append(cur_blocks_in_part)
            cur_b = bytearray()
            cur_chunks = 0
            cur_blocks_in_part = 0

        if is_zero_blk(b):
            # Fill chunk header: chunk_type=0xCAC2, reserved=0, chunk_sz=1, total_sz=16
            cur_b.extend(struct.pack('<HHII', 0xCAC2, 0, 1, 16) + b)
            cur_chunks += 1
        else:
            # Raw chunk: chunk_type=0xCAC1, reserved=0, chunk_sz=1, total_sz=12+4096
            cur_b.extend(struct.pack('<HHII', 0xCAC1, 0, 1, 12 + BLK) + b)
            cur_chunks += 1
        cur_blocks_in_part += 1

if cur_blocks_in_part > 0:
    hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
    part_bytes.append(hdr + bytes(cur_b))

print(f'Created {len(part_bytes)} sparse parts; sizes: {[len(p) for p in part_bytes]}')
for i, pb in enumerate(part_bytes):
    out_p = Path(f'/mnt/e/AI2/tmp/elish-r150-cable/disk-install/sparse-{i+1}.img')
    out_p.write_bytes(pb)
    print(f'sparse-{i+1}.img size={len(pb)} SHA256={hashlib.sha256(pb).hexdigest()[:16]}')
