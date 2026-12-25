from pathlib import Path
import subprocess as s, re

root = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
out = '/tmp/shill_b37'
Path(out).unlink(missing_ok=True)
s.run(['debugfs', '-R', f'dump /usr/bin/shill {out}', root], check=True, capture_output=True)
b = Path(out).read_bytes()
seen = set()
for m in re.finditer(rb'[a-z][a-z0-9_-]{2,35}\x00', b):
    st = m.group()[:-1].decode()
    if st not in seen and any(w in st for w in ['device', 'interface', 'ignore', 'blacklist', 'whitelist', 'skip']):
        seen.add(st)
        if len(st) < 36:
            print(st)
