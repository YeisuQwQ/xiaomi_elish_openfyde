from pathlib import Path
import re

b = Path('/tmp/shill_b37').read_bytes()
keys = set()
for m in re.finditer(rb'[A-Za-z0-9_]{3,40}\x00', b):
    s = m.group()[:-1].decode()
    if s.isupper() and '_' in s and any(k in s for k in ('NET', 'DRIVER', 'SUBSYSTEM', 'DEVNAME', 'DEVPATH', 'ID_', 'INTERFACES')):
        keys.add(s)
for k in sorted(keys):
    print(k)
