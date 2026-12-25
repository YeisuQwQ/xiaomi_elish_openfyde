import gzip
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c


WORK = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55')
SRC = WORK/'linux-src'
RAMDISK = WORK/'stage0.cpio.gz'
BUILD = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
MARKER = b'ELISH04-EARLY-KERNEL-ENTRY\n'


def patch_head():
    path = SRC/'arch/arm64/kernel/head.S'
    text = path.read_text()
    if 'elish04_early_marker' in text:
        raise RuntimeError('early marker already present')
    old = '\tmov\tx21, x0\t\t\t\t// x21=FDT\n\n\tadr_l\tx0, boot_args'
    new = '\n'.join([
        '\tmov\tx21, x0',
        '\tadr_l\tx4, elish04_early_marker',
        '\tmovz\tx5, #0xb000, lsl #16',
        '\tadd\tx5, x5, #12',
        '\tmov\tx6, #27',
        '1:',
        '\tldrb\tw7, [x4], #1',
        '\tstrb\tw7, [x5], #1',
        '\tsubs\tx6, x6, #1',
        '\tb.ne\t1b',
        '\tmovz\tx4, #0xb000, lsl #16',
        '\tmovz\tw5, #0x4244',
        '\tmovk\tw5, #0x4347, lsl #16',
        '\tstr\tw5, [x4]',
        '\tstr\twzr, [x4, #4]',
        '\tmov\tw5, #27',
        '\tstr\tw5, [x4, #8]',
        '',
        '\tadr_l\tx0, boot_args',
    ])
    if text.count(old) != 1:
        raise RuntimeError('unexpected preserve_boot_args anchor')
    text = text.replace(old, new)
    old_offset = '\tb\tprimary_entry\t\t\t// branch to kernel start, magic\n\t.quad\t0\t\t\t\t// Image load offset from start of RAM, little-endian'
    new_offset = '\tb\tprimary_entry\t\t\t// branch to kernel start, magic\n\t.quad\t0x80000\t\t\t\t// Image load offset from start of RAM, little-endian'
    if text.count(old_offset) != 1:
        raise RuntimeError('unexpected Image offset anchor')
    text = text.replace(old_offset, new_offset)
    text += '\n\t.section .rodata\nelish04_early_marker:\n\t.ascii "ELISH04-EARLY-KERNEL-ENTRY\\n"\n'
    path.write_text(text)


def pack(out, image, ramdisk):
    kernel = image.read_bytes()
    rd = ramdisk.read_bytes()
    b.require(gzip.decompress(rd)[:6] in (b'070701', b'070702'), 'invalid ramdisk')
    page = 4096
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(kernel), len(rd), 503318076, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % page)
    package = out/'elish04-csot-stage0-early-v5-TEMP-ONLY.img'
    with package.open('xb') as f:
        for data in (header, kernel, rd):
            f.write(align(data))
    return package


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.is_dir(), 'work tree missing')
    b.require(RAMDISK.is_file() and RAMDISK.resolve(strict=True) == RAMDISK, 'ramdisk missing')
    out = c.BASE/('fastboot-stage0-early-v5-'+tempfile._get_candidate_names().__next__())
    out.mkdir()
    patch_head()
    env = {**os.environ, 'LC_ALL': 'C'}
    for name in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(name, None)
    with (out/'build.log').open('w') as log:
        subprocess.run([*BUILD, '-j4', 'Image'], cwd=SRC, env=env, stdin=subprocess.DEVNULL,
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=7200)
    image = out/'Image-stage0-early'
    shutil.copyfile(SRC/'arch/arm64/boot/Image', image)
    shutil.copyfile(SRC/'elish-csot-stage0.dtb', out/'elish-csot-stage0.dtb')
    raw = image.read_bytes()
    b.require(raw.count(MARKER) == 1, 'early marker missing')
    b.require(struct.unpack_from('<Q', raw, 8)[0] == 0x80000, 'text_offset not 0x80000')
    b.require(len(raw) <= struct.unpack_from('<Q', raw, 16)[0], 'kernel exceeds image_size')
    package = pack(out, image, RAMDISK)
    manifest = {
        'scope': 'temporary Fastboot stage-0 with embedded CSOT DTB and earliest-entry ramoops marker',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'early_marker': MARKER.decode(),
        'text_offset': 0x80000,
        'image_size': struct.unpack_from('<Q', raw, 16)[0],
        'kernel_size': len(raw),
        'ramdisk_bytes': RAMDISK.stat().st_size,
        'embedded_dtb_sha256': b.sha(out/'elish-csot-stage0.dtb'),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (image, out/'elish-csot-stage0.dtb', package)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(out, flush=True)


if __name__ == '__main__':
    main()
