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
DTB_SHA = '2735da089dbd99253b7e3ae8c6b2e6f1938af3087d69bcc1e288896b6b8fa9f0'
OS_VERSION = 503318076


def pack(out, image, dtb, ramdisk):
    page = 4096
    kernel = image.read_bytes()
    tree = dtb.read_bytes()
    offset = c.dt_offset(kernel)
    rd = ramdisk.read_bytes()
    b.require(gzip.decompress(rd)[:6] in (b'070701', b'070702'), 'invalid ramdisk')
    header = struct.pack('<8s9I1536s', b'ANDROID!', offset+len(tree), len(rd), OS_VERSION, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % page)
    path = out/'elish04-csot-stage0-builtin-v2-TEMP-ONLY.img'
    with path.open('xb') as f:
        for data in (header, kernel+bytes(offset-len(kernel))+tree, rd):
            f.write(align(data))
    return path


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.parent == c.BASE, SRC)
    b.pin(SRC/'Image-stage0-builtin', IMAGE_SHA)
    b.pin(SRC/'elish-csot-stage0.dtb', DTB_SHA)
    b.require(RAMDISK.is_file() and RAMDISK.resolve(strict=True) == RAMDISK, 'ramdisk missing')
    out = c.BASE/('fastboot-stage0-builtin-v2-'+tempfile._get_candidate_names().__next__())
    out.mkdir()
    for name in ('Image-stage0-builtin', 'elish-csot-stage0.dtb'):
        shutil.copyfile(SRC/name, out/name)
        b.pin(out/name, b.sha(SRC/name))
    package = pack(out, out/'Image-stage0-builtin', out/'elish-csot-stage0.dtb', RAMDISK)
    manifest = {
        'scope': 'temporary Fastboot stage-0 with embedded CSOT DTB, matching OrangeFox os_version and nonempty ramdisk',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'os_version': OS_VERSION,
        'ramdisk_sha256': b.sha(RAMDISK),
        'ramdisk_bytes': RAMDISK.stat().st_size,
        'embedded_dtb_sha256': DTB_SHA,
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (out/'Image-stage0-builtin', out/'elish-csot-stage0.dtb', package)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(out, flush=True)


if __name__ == '__main__':
    main()
