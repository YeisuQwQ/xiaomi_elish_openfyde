from pathlib import Path
import subprocess as s, re

root = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
s.run(['debugfs', '-R', 'dump /usr/bin/shill /tmp/shill_bin', root], check=True, capture_output=True)
b = Path('/tmp/shill_bin').read_bytes()
toks = sorted(set(m.group()[:-1].decode() for m in re.finditer(rb'[a-z][a-z0-9_-]{3,40}\x00', b)))
print('shill flag-like strings with ignore/blacklist/filter/device:')
for t in toks:
    if any(k in t for k in ['ignore', 'blacklist', 'whitelist', 'filter', 'exclude']) or 'device' in t and '-' in t:
        if len(t) < 40:
            print(' ', t)

# Also check ip binary path in rootfs
for p in ['/sbin/ip', '/usr/sbin/ip', '/bin/ip', '/usr/bin/ip']:
    r = s.run(['debugfs', '-R', f'stat {p}', root], capture_output=True, text=True)
    if 'Inode:' in r.stdout:
        print('EXISTS:', p)

# Check udev rules for usb0 and network handling in /lib/udev/rules.d /etc/udev/rules.d
r = s.run(['debugfs', '-R', 'ls -l /usr/lib/udev/rules.d', root], capture_output=True, text=True)
print('udev rules dir sample:', r.stdout[:800])
