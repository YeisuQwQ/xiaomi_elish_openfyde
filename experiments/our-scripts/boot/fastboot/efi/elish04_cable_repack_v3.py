import gzip
import hashlib
import json
import shutil
import struct
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c


SRC = c.BASE/'fastboot-stage0-builtin-et0pl6po'
WORK = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55')
RAMDISK = WORK/'stage0.cpio.gz'
IMAGE_SHA = '067d156737ca03885393a4100014014630dd029e992cb87b12f0df75ec62a220'
OS_VERSION = 503318076


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.parent == c.BASE, SRC)
    b.pin(SRC/'Image-stage0-builtin', IMAGE_SHA)
    b.require(RAMDISK.is_file() and RAMDISK.resolve(strict=True) == RAMDISK, 'ramdisk missing')
    out = c.BASE/('fastboot-stage0-builtin-v3-'+tempfile._get_candidate_names().__next__())
    out.mkdir()
    kernel = (SRC/'Image-stage0-builtin').read_bytes()
    ramdisk = RAMDISK.read_bytes()
    b.require(gzip.decompress(ramdisk)[:6] in (b'070701', b'070702'), 'invalid ramdisk')
    image_size = struct.unpack_from('<Q', kernel, 16)[0]
    b.require(len(kernel) <= image_size, 'kernel exceeds declared image_size')
    page = 4096
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(kernel), len(ramdisk), OS_VERSION, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % page)
    package = out/'elish04-csot-stage0-builtin-v3-TEMP-ONLY.img'
    with package.open('xb') as f:
        for data in (header, kernel, ramdisk):
            f.write(align(data))
    shutil.copyfile(SRC/'Image-stage0-builtin', out/'Image-stage0-builtin')
    shutil.copyfile(SRC/'elish-csot-stage0.dtb', out/'elish-csot-stage0.dtb')
    manifest = {
        'scope': 'temporary Fastboot stage-0: mainline kernel with embedded CSOT DTB, no appended DTB, kernel-only v3',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'os_version': OS_VERSION,
        'arm64_image_size': image_size,
        'kernel_size': len(kernel),
        'ramdisk_bytes': len(ramdisk),
        'ramdisk_sha256': b.sha(RAMDISK),
        'embedded_dtb_sha256': b.sha(out/'elish-csot-stage0.dtb'),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (out/'Image-stage0-builtin', out/'elish-csot-stage0.dtb', package)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(out, flush=True)


if __name__ == '__main__':
    main()
