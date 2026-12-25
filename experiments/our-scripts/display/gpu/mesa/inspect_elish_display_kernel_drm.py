import gzip
import re
from pathlib import Path

bundle = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-display.ew1oHglz/stage')
raw = (bundle / 'Image').read_bytes()
start = raw.index(b'IKCFG_ST') + 8
config = gzip.decompress(raw[start:raw.index(b'IKCFG_ED', start)]).decode()
for line in config.splitlines():
    if re.search(r'CONFIG_DRM_(VIRTIO_GPU|VMWGFX|BOCHS|QXL|VKMS|UDL|MGAG200)|CONFIG_VIRTIO_(PCI|INPUT|GPU)|CONFIG_FB_VESA|CONFIG_DRM_FBDEV', line):
        print(line)
mods = sorted(str(p.relative_to(bundle / 'lib/modules')) for p in (bundle / 'lib/modules').rglob('*') if p.name.endswith(('.ko', '.ko.zst', '.ko.xz')) and re.search(r'vmwgfx|bochs|qxl|virtio|vkms|udl', p.name))
print('modules:', mods[:40])
