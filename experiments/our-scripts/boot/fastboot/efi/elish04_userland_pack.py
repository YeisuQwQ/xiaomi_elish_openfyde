import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from elish04_cable_verify import STOCK_MKBOOTIMG, boot_parts


def main():
    d = Path(sys.argv[1]).resolve(strict=True)
    s = json.loads((d/'manifest.json').read_text())
    img = d/'Image-userland'
    gz = d/'userland.cpio.gz'
    b.pin(img, s['image_sha256'])
    b.require(gz.read_bytes() in img.read_bytes(), 'userland initramfs absent from Image')
    rd = gz.read_bytes()
    raw = img.read_bytes()
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(raw), len(rd), 503318076, 1580, 0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda x: x + bytes(-len(x) % 4096)
    pkg = d/'elish04-userland-TEMP-ONLY.img'
    with pkg.open('wb') as f:
        for x in (header, raw, rd):
            f.write(align(x))
    fields, kdt, rd2 = boot_parts(pkg.read_bytes())
    b.require(kdt == raw and rd2 == rd and fields['cmdline'] == c.CMDLINE, 'v3 fields mismatch')
    work = Path(tempfile.mkdtemp(prefix='ul-pack.', dir=b.LAB))
    kf, rf = work/'k', work/'r'
    kf.write_bytes(raw)
    rf.write_bytes(rd)
    ctrl = work/'aosp.img'
    osv = 503318076
    ver, patch = osv >> 11, osv & 0x7ff
    year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
    b.run(['python3', '-B', STOCK_MKBOOTIMG, '--header_version', '3', '--kernel', kf, '--ramdisk', rf,
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', ctrl], timeout=90)
    b.require(ctrl.read_bytes() == pkg.read_bytes(), 'AOSP rebuild mismatch')
    out = {'package': str(pkg), 'bytes': pkg.stat().st_size, 'sha256': b.sha(pkg),
           'kernel_bytes': len(raw), 'ramdisk_bytes': len(rd), 'ramdisk_sha256': b.sha(gz),
           'aosp_mkbootimg_identical': True}
    (d/'package.json').write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2), flush=True)


if __name__ == '__main__':
    main()
