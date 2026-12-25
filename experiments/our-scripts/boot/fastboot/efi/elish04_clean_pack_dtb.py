import hashlib
import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from elish04_cable_verify import boot_parts, STOCK_MKBOOTIMG


def main():
    build_dir = Path(sys.argv[1]).resolve(strict=True)
    manifest = json.loads((build_dir/'manifest.json').read_text())
    image = (build_dir/'Image-clean').read_bytes()
    dtb = (build_dir/'elish-csot-hybrid.dtb').read_bytes()
    rd = (build_dir/'stage0.cpio.gz').read_bytes()
    b.pin(build_dir/'Image-clean', manifest['outputs']['Image-clean']['sha256'])
    b.pin(build_dir/'elish-csot-hybrid.dtb', manifest['outputs']['elish-csot-hybrid.dtb']['sha256'])

    image_size = struct.unpack_from('<Q', image, 16)[0]
    b.require(len(image) <= image_size < 96*2**20, 'invalid ARM64 image_size')
    dt_off = (image_size + 4095) & -4096
    kpayload = image + bytes(dt_off - len(image)) + dtb
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(kpayload), len(rd), 503318076, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda d: d + bytes(-len(d) % 4096)
    pkg = build_dir/'elish04-clean-csot-dtb-TEMP-ONLY.img'
    with pkg.open('wb') as f:
        for d in (header, kpayload, rd):
            f.write(align(d))

    fields, kdt, rd_check = boot_parts(pkg.read_bytes())
    b.require(kdt == kpayload and rd_check == rd and fields['cmdline'] == c.CMDLINE, 'package roundtrip mismatch')
    b.require(kpayload[:len(image)] == image and kpayload[dt_off:] == dtb and len(dtb) >= 40, 'appended DTB offset mismatch')

    work = Path(tempfile.mkdtemp(prefix='c04-clean-mkb.', dir=b.LAB))
    kf, rf = work/'k.bin', work/'r.gz'
    kf.write_bytes(kpayload)
    rf.write_bytes(rd)
    ctrl = work/'aosp.img'
    osv = 503318076
    ver, patch = osv >> 11, osv & 0x7ff
    a, bv, cv = (ver >> 14) & 0x7f, (ver >> 7) & 0x7f, ver & 0x7f
    year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
    b.run(['python3', '-B', STOCK_MKBOOTIMG, '--header_version', '3', '--kernel', kf, '--ramdisk', rf,
           '--os_version', f'{a}.{bv}.{cv}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', ctrl], timeout=40)
    b.require(ctrl.read_bytes() == pkg.read_bytes(), 'AOSP mkbootimg mismatch')

    info = {'file': str(pkg), 'bytes': pkg.stat().st_size, 'sha256': b.sha(pkg),
            'kernel_payload_bytes': len(kpayload), 'arm64_image_size': image_size,
            'dtb_offset_in_payload': dt_off, 'dtb_sha256': b.sha(build_dir/'elish-csot-hybrid.dtb'),
            'aosp_mkbootimg_identical': True}
    (build_dir/'appended-package.json').write_text(json.dumps(info, indent=2) + '\n')
    print(json.dumps(info, indent=2), flush=True)


if __name__ == '__main__':
    main()
