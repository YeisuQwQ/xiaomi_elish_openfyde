import subprocess as s
from pathlib import Path

root = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
r = s.run(['debugfs', '-R', 'ls -p /etc/init', root], capture_output=True, text=True)
names = [x.split('/')[5] for x in r.stdout.splitlines() if x.startswith('/')]
usb_names = [n for n in names if 'usb' in n.lower() or 'network' in n.lower() or 'serial' in n.lower() or 'adb' in n.lower()]
print('USB/network related init jobs:', usb_names)

for n in usb_names:
    out = f'/tmp/init_{n}'
    Path(out).unlink(missing_ok=True)
    s.run(['debugfs', '-R', f'dump /etc/init/{n} {out}', root], check=True, capture_output=True)
    p = Path(out)
    if p.exists() and p.stat().st_size < 20000:
        print(f'=== {n} ===')
        print(p.read_text(errors='replace')[:1200])
