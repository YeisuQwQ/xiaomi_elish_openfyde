from pathlib import Path
import subprocess as s, zlib

p = Path('/mnt/e/AI2/tmp/elish04_pack_image.py')
print('=== pack script ===')
print(p.read_text(errors='replace')[:3500])
