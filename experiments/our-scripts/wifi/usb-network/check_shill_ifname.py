from pathlib import Path
import re

b = Path('/tmp/shill_b37').read_bytes()
# Find short strings with eth, usb, lo, interface prefix rules
for m in re.finditer(rb'[ -~]{2,60}\x00', b):
    s = m.group()[:-1].decode()
    if s in ('lo', 'eth', 'usb', 'wlan', 'wwan', 'bond', 'br', 'tun', 'tap', 'rndis') or 'kInterfaceName' in s or 'prefix' in s.lower() and len(s) < 30 or ('eth' in s and len(s) < 18):
        print(repr(s))
