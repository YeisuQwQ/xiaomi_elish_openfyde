from pathlib import Path
import re

b = Path('/tmp/shill_bin').read_bytes()
# Find printable strings containing 'ignore' or 'filter'
for m in re.finditer(rb'[ -~]{5,120}\x00', b):
    s = m.group()[:-1].decode()
    if ('ignore' in s.lower() or 'device_type' in s or 'usb0' in s or 'intrinsic' in s or 'link' in s.lower() and 'filter' in s.lower()):
        print(s)
