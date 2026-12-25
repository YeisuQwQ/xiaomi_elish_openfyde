import json
import shutil
import struct
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c


SRC = c.BASE/'fastboot-stage0-builtin-v3-_txuv8wv'
IMAGE_SHA = '067d156737ca03885393a4100014014630dd029e992cb87b12f0df75ec62a220'
TEXT_OFFSET = 0x80000


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.parent == c.BASE, SRC)
    b.pin(SRC/'Image-stage0-builtin', IMAGE_SHA)
    out = c.BASE/('fastboot-stage0-builtin-v4-'+tempfile._get_candidate_names().__next__())
    out.mkdir()
    image = bytearray((SRC/'Image-stage0-builtin').read_bytes())
    b.require(struct.unpack_from('<Q', image, 8)[0] == 0, 'unexpected text_offset')
    struct.pack_into('<Q', image, 8, TEXT_OFFSET)
    (out/'Image-stage0-builtin').write_bytes(image)
    shutil.copyfile(SRC/'elish-csot-stage0.dtb', out/'elish-csot-stage0.dtb')
    src = (SRC/'elish04-csot-stage0-builtin-v3-TEMP-ONLY.img').read_bytes()
    ks, rs = struct.unpack_from('<II', src, 8)
    ramdisk_start = (4096+ks+4095)&-4096
    ramdisk = src[ramdisk_start:ramdisk_start+rs]
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(image), len(ramdisk), 503318076, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % 4096)
    package = out/'elish04-csot-stage0-builtin-v4-TEMP-ONLY.img'
    with package.open('xb') as f:
        for data in (header, bytes(image), ramdisk):
            f.write(align(data))
    manifest = {
        'scope': 'temporary Fastboot stage-0: mainline embedded-DTB kernel, kernel-only v3, text_offset=0x80000',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'text_offset': TEXT_OFFSET,
        'image_size': struct.unpack_from('<Q', image, 16)[0],
        'kernel_size': len(image),
        'ramdisk_bytes': len(ramdisk),
        'embedded_dtb_sha256': b.sha(out/'elish-csot-stage0.dtb'),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (out/'Image-stage0-builtin', out/'elish-csot-stage0.dtb', package)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(out, flush=True)


if __name__ == '__main__':
    main()
