import gzip
import hashlib
import json
import os
import struct
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
from run_elish_r150_display_probe import record


FOX = Path('/mnt/d/YeisuQwQ/Downloads/elish.img')
FOX_SHA = '9222c57e1c2250def7f4dfd1ebc232cd08de4c6550c5dcf2b9e5d0c4141b251f'
SRC = b.TOOLS/'elish04_carrier_init.c'
OUT = c.BASE/('carrier-stage0-'+tempfile._get_candidate_names().__next__())


def main():
    b.pin(FOX, FOX_SHA)
    b.require(SRC.is_file() and SRC.resolve(strict=True) == SRC, SRC)
    OUT.mkdir()
    init = OUT/'init'
    b.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-march=armv8.2-a+norcpc', '-Wall', '-Wextra', '-Werror',
           '-fstack-protector-strong', '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-s', SRC, '-o', init])
    b.require(not b.elf_deps(init), 'init not static')
    cpio = bytearray()
    cpio += record(1, 'dev', 0o40755)
    cpio += record(2, 'proc', 0o40555)
    cpio += record(3, 'sys', 0o40555)
    cpio += record(4, 'dev/console', 0o20600, rdev=(5, 1))
    cpio += record(5, 'dev/kmsg', 0o20600, rdev=(1, 11))
    cpio += record(6, 'init', 0o100755, init.read_bytes())
    cpio += record(0, 'TRAILER!!!', 0)
    ramdisk = gzip.compress(bytes(cpio), compresslevel=6, mtime=0)
    fox = FOX.read_bytes()
    ks, rs = struct.unpack_from('<II', fox, 8)
    kernel = fox[4096:4096+ks]
    page = 4096
    header = struct.pack('<8s9I1536s', b'ANDROID!', ks, len(ramdisk), 503318076, 1580, 0, 0, 0, 0, 3, b'twrpfastboot=1')
    align = lambda data: data + bytes(-len(data) % page)
    image = OUT/'carrier-stock-kernel-TEMP-ONLY.img'
    with image.open('xb') as f:
        for data in (header, kernel, ramdisk):
            f.write(align(data))
    (OUT/'ramdisk.cpio.gz').write_bytes(ramdisk)
    manifest = {
        'scope': 'offline carrier test: known OrangeFox kernel with minimal init; no flash',
        'source_recovery_sha256': FOX_SHA,
        'kernel_sha256': hashlib.sha256(kernel).hexdigest(),
        'ramdisk_sha256': hashlib.sha256(ramdisk).hexdigest(),
        'image_sha256': hashlib.sha256(image.read_bytes()).hexdigest(),
        'image_bytes': image.stat().st_size,
        'real_device_tested': False,
        'authorized_to_flash': False,
    }
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(OUT, flush=True)


if __name__ == '__main__':
    main()
