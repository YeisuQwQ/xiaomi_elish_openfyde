import json
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_cable_build as c
from elish04_cable_verify import STOCK_MKBOOTIMG, boot_parts


def main():
    d = Path(sys.argv[1]).resolve(strict=True)
    out_name = sys.argv[2]
    manifest = Path(sys.argv[3]) if len(sys.argv) > 3 else d/'slim-kernel.json'
    s = json.loads(manifest.read_text())
    img = Path(s['hardware_image'])
    b.pin(img, s['hardware_sha256'])
    ram_name = s.get('ramdisk_name', 'mesa.cpio.gz')
    if not (d/ram_name).is_file():
        ram_name = 'slim.cpio.gz'
    rd = (d/ram_name).read_bytes()
    raw = img.read_bytes()
    b.require(rd in raw, 'ramdisk not embedded in Image')
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(raw), len(rd), 503318076, 1580, 0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda x: x + bytes(-len(x) % 4096)
    pkg = d/out_name
    with pkg.open('wb') as f:
        for x in (header, raw, rd):
            f.write(align(x))
    fields, kdt, rd2 = boot_parts(pkg.read_bytes())
    b.require(kdt == raw and rd2 == rd and fields['cmdline'] == c.CMDLINE, 'v3 fields mismatch')
    work = Path(tempfile.mkdtemp(prefix='pack-image.', dir=b.LAB))
    kf, rf = work/'k', work/'r'
    kf.write_bytes(raw)
    rf.write_bytes(rd)
    ctrl = work/'a.img'
    osv = 503318076
    ver, patch = osv >> 11, osv & 0x7ff
    year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
    b.run(['python3', '-B', STOCK_MKBOOTIMG, '--header_version', '3', '--kernel', kf, '--ramdisk', rf,
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', ctrl], timeout=90)
    b.require(ctrl.read_bytes() == pkg.read_bytes(), 'AOSP mkbootimg rebuild mismatch')
    info = {'package': str(pkg), 'bytes': pkg.stat().st_size, 'sha256': b.sha(pkg),
            'kernel_bytes': len(raw), 'kernel_sha256': b.sha(img), 'ramdisk_bytes': len(rd),
            'aosp_mkbootimg_identical': True}
    (d/(out_name+'.json')).write_text(json.dumps(info, indent=2) + '\n')
    print(json.dumps(info, indent=2), flush=True)


if __name__ == '__main__':
    main()
