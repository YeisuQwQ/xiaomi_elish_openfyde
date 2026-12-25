import argparse
import gzip
import hashlib
import json
import os
import struct
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
import elish04_cable_verify as v


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('build', type=Path)
    args = parser.parse_args()
    source = args.build.resolve(strict=True)
    b.require(os.geteuid() != 0 and source.parent == c.BASE and source.name.startswith('fastboot-stage0-builtin-'), source)
    manifest = json.loads((source/'manifest.json').read_text())
    for name in ('Image-stage0-builtin', 'elish-csot-stage0.dtb', v.PACKAGED):
        b.pin(source/name, manifest['outputs'][name]['sha256'])
    image = (source/'Image-stage0-builtin').read_bytes()
    dtb = (source/'elish-csot-stage0.dtb').read_bytes()
    b.require(image.count(dtb) == 1 and manifest['embedded_dtb_occurrences_in_image'] == 1, 'embedded DTB check')
    b.require(b'ELISH04-CABLE using embedded CSOT DTB' in image, 'fallback string missing')
    package = (source/v.PACKAGED).read_bytes()
    fields, kdt, rd = v.boot_parts(package)
    offset = c.dt_offset(image)
    b.require(fields['cmdline'] == c.CMDLINE and kdt == image + bytes(offset-len(image)) + dtb, 'package mismatch')
    b.require(gzip.decompress(rd) == v.record(0, 'TRAILER!!!', 0), 'ramdisk mismatch')
    compiled = c.cfg(c.embedded(source/'Image-stage0-builtin'))
    b.require(all(compiled.get(k) == 'y' for k in ('CMDLINE_FORCE', 'INITRAMFS_FORCE', 'SECURITY', 'SECURITY_SELINUX', 'SECCOMP', 'PSTORE_CONSOLE')), 'config guard')
    b.require(all(compiled.get(k, 'n') == 'n' for k in (*c.BLOCK_OFF, 'BOOT_CONFIG', 'BLK_DEV_RAM')), 'block guard')
    native = Path(tempfile.mkdtemp(prefix='c04-builtin-v3.', dir=b.LAB))
    kfile = native/'v3-kernel'
    rfile = native/'v3-ramdisk'
    kfile.write_bytes(kdt)
    rfile.write_bytes(rd)
    control = native/'aosp-control.img'
    b.run(['python3', '-B', v.STOCK_MKBOOTIMG, '--header_version', '3', '--kernel', kfile, '--ramdisk', rfile,
           '--cmdline', c.CMDLINE, '-o', control], timeout=40)
    b.require(control.read_bytes() == package, 'AOSP v3 mismatch')
    report = Path(tempfile.mkdtemp(prefix='verify-builtin-', dir=source))
    work = Path(tempfile.mkdtemp(prefix='c04-uefi.', dir=b.LAB))
    dest = report/'marked-virt-dtb'
    dest.mkdir()
    result = v.fixture(work, dest, source/'Image-stage0-builtin', True, True)
    (report/'verified.json').write_text(json.dumps({
        'scope': 'offline positive-path test with marked virt DTB; real-hardware fallback not simulated',
        'image_sha256': hashlib.sha256(image).hexdigest(),
        'package_sha256': hashlib.sha256(package).hexdigest(),
        'embedded_dtb_sha256': hashlib.sha256(dtb).hexdigest(),
        'embedded_dtb_occurrences_in_image': image.count(dtb),
        'v3_rebuild_byte_identical': True,
        'positive_case': result,
        'real_hardware_tested': False,
        'authorized_to_flash': False,
    }, indent=2)+'\n')
    print('BUILTIN VERIFY', report, flush=True)


if __name__ == '__main__':
    main()
