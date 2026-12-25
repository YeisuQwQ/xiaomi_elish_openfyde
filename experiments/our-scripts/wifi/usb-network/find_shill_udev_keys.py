from pathlib import Path
import re

b = Path('/tmp/shill_b37').read_bytes()
for m in re.finditer(rb'[A-Z][A-Z0-9_]{3,45}\x00', b):
    s = m.group()[:-1].decode()
    if 'ID_' in s or 'UDEV' in s or 'SHILL' in s or 'NET_' in s:
        print(s)
