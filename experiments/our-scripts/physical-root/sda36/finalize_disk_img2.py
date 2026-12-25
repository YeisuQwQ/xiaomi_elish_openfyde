from pathlib import Path
import subprocess as s
import struct, hashlib

root = Path('/tmp/disk-build-v1/rootfs.ext4')

# Write small job files via debugfs (no loop mount needed!)
jobs = {
    '/etc/init/elish-load-modules.conf': '''description "Load WiFi modules early"
start on starting pre-startup
task
script
  /sbin/modprobe ath11k_pci 2>/dev/null || /usr/sbin/modprobe ath11k_pci 2>/dev/null || true
  sleep 2
  /bin/ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
  /bin/ip link set wlan0 up 2>/dev/null || true
end script
''',
    '/etc/udev/rules.d/90-elish-wifi-mac.rules': 'SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/sh -c \'ip link set dev %k down; ip link set dev %k address 02:11:22:33:44:55; ip link set dev %k up\'"\n',
}
cmds = ['mkdir /etc/udev', 'mkdir /etc/udev/rules.d']
for rel, txt in jobs.items():
    tf = Path('/tmp/job_' + Path(rel).name)
    tf.write_text(txt)
    cmds += [f'rm {rel}', f'write {tf} {rel}', f'set_inode_field {rel} mode 0100644']
sf = Path('/tmp/finalize.cmds')
sf.write_text('\n'.join(cmds) + '\n')
r = s.run(['debugfs', '-w', '-f', str(sf), str(root)], capture_output=True, text=True)
print('debugfs done')
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Convert raw ext4 to Android sparse parts (<= 512MB per part, well below 768MB fastboot limit)
BLK = 4096
CHUNK_BLOCKS = 131072
part_bytes = []
cur_b = bytearray()
cur_chunks = 0
cur_blocks_in_part = 0

with root.open('rb') as f:
    while True:
        b = f.read(BLK)
        if not b:
            break
        if cur_blocks_in_part >= CHUNK_BLOCKS:
            hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
            part_bytes.append(hdr + bytes(cur_b))
            cur_b = bytearray()
            cur_chunks = 0
            cur_blocks_in_part = 0
        if b == b'\x00' * BLK:
            cur_b.extend(struct.pack('<HHII', 0xCAC2, 0, 1, 16) + b)
        else:
            cur_b.extend(struct.pack('<HHII', 0xCAC1, 0, 1, 12 + BLK) + b)
        cur_chunks += 1
        cur_blocks_in_part += 1

if cur_blocks_in_part > 0:
    hdr = struct.pack('<I4H4I', 0xed26ff3a, 1, 0, 28, 12, BLK, cur_blocks_in_part, cur_chunks, 0)
    part_bytes.append(hdr + bytes(cur_b))

print(f'Total sparse parts: {len(part_bytes)}')
out_dir = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install')
for i, pb in enumerate(part_bytes):
    p = out_dir/f'sparse-{i+1}.img'
    p.write_bytes(pb)
    print(f'wrote {p.name}: {len(pb)} bytes, sha={hashlib.sha256(pb).hexdigest()[:16]}')
