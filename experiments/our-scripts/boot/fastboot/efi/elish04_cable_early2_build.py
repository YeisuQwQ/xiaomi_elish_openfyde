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
MARKERS = {
    'entry': 'ELISH04-EARLY-KERNEL-ENTRY\n',
    'after_init': 'ELISH04-AFTER-INIT-KERNEL-EL\n',
    'after_cpu_setup': 'ELISH04-AFTER-CPU-SETUP\n',
    'enter_enable_mmu': 'ELISH04-ENTER-ENABLE-MMU\n',
    'no_granule': 'ELISH04-NO-GRANULE\n',
}


def patch_head():
    path = SRC/'arch/arm64/kernel/head.S'
    text = path.read_text()
    if 'elish04_marker_after_init' in text:
        raise RuntimeError('second-stage markers already present')
    macro = '\n'.join([
        '\t.macro\telish04_mark label, len',
        '\tadr_l\tx4, \\label',
        '\tmovz\tx5, #0xb000, lsl #16',
        '\tadd\tx5, x5, #12',
        '\tmov\tx6, #\\len',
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
        '\tmov\tw5, #\\len',
        '\tstr\tw5, [x4, #8]',
        '\t.endm',
        '',
    ])
    anchor = '\t.section ".idmap.text","a"\n'
    if anchor not in text:
        raise RuntimeError('idmap anchor')
    text = text.replace(anchor, anchor+macro, 1)
    lines = text.splitlines()
    out = []
    skip = False
    for line in lines:
        if 'adr_l' in line and 'elish04_early_marker' in line:
            out.append('\telish04_mark\telish04_marker_entry, %d' % len(MARKERS['entry'].encode()))
            skip = True
            continue
        if skip:
            if 'str\tw5, [x4, #8]' in line:
                skip = False
            continue
        out.append(line)
    text = '\n'.join(out)+'\n'
    text = text.replace('\tmov\tx20, x0\n', '\tmov\tx20, x0\n\telish04_mark\telish04_marker_after_init, %d\n' % len(MARKERS['after_init'].encode()), 1)
    text = text.replace('\tbl\t__cpu_setup\t\t\t// initialise processor\n', '\tbl\t__cpu_setup\t\t\t// initialise processor\n\telish04_mark\telish04_marker_after_cpu_setup, %d\n' % len(MARKERS['after_cpu_setup'].encode()), 1)
    text = text.replace('SYM_FUNC_START(__enable_mmu)\n', 'SYM_FUNC_START(__enable_mmu)\n\telish04_mark\telish04_marker_enter_enable_mmu, %d\n' % len(MARKERS['enter_enable_mmu'].encode()), 1)
    text = text.replace('SYM_FUNC_START_LOCAL(__no_granule_support)\n', 'SYM_FUNC_START_LOCAL(__no_granule_support)\n\telish04_mark\telish04_marker_no_granule, %d\n' % len(MARKERS['no_granule'].encode()), 1)
    if text.count('\telish04_mark\t') != 5:
        raise RuntimeError('marker call insertion count')
    text += '\n'.join([
        '\telish04_marker_after_init:',
        '\t.ascii "%s"' % MARKERS['after_init'].replace('\n', '\\n'),
        '\telish04_marker_after_cpu_setup:',
        '\t.ascii "%s"' % MARKERS['after_cpu_setup'].replace('\n', '\\n'),
        '\telish04_marker_enter_enable_mmu:',
        '\t.ascii "%s"' % MARKERS['enter_enable_mmu'].replace('\n', '\\n'),
        '\telish04_marker_no_granule:',
        '\t.ascii "%s"' % MARKERS['no_granule'].replace('\n', '\\n'),
        '',
    ])
    path.write_text(text)


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.is_dir(), 'work tree missing')
    b.require(RAMDISK.is_file() and RAMDISK.resolve(strict=True) == RAMDISK, 'ramdisk missing')
    out = c.BASE/('fastboot-stage0-early-v6-'+tempfile._get_candidate_names().__next__())
    out.mkdir()
    patch_head()
    env = {**os.environ, 'LC_ALL': 'C'}
    for name in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(name, None)
    with (out/'build.log').open('w') as log:
        subprocess.run([*BUILD, '-j4', 'Image'], cwd=SRC, env=env, stdin=subprocess.DEVNULL,
                       stdout=log, stderr=subprocess.STDOUT, check=True, timeout=7200)
    image = out/'Image-stage0-early2'
    shutil.copyfile(SRC/'arch/arm64/boot/Image', image)
    dtb = out/'elish-csot-stage0.dtb'
    shutil.copyfile(SRC/'arch/arm64/boot/dts/qcom/elish-csot-stage0.dtb', dtb)
    raw = image.read_bytes()
    b.require(all(v.encode() in raw for v in MARKERS.values()), 'missing marker')
    b.require(struct.unpack_from('<Q', raw, 8)[0] == 0x80000, 'text_offset')
    rd = RAMDISK.read_bytes()
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(raw), len(rd), 503318076, 1580, 0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda data: data + bytes(-len(data) % 4096)
    package = out/'elish04-csot-stage0-early-v6-TEMP-ONLY.img'
    with package.open('xb') as f:
        for data in (header, raw, rd):
            f.write(align(data))
    manifest = {
        'scope': 'temporary Fastboot stage-0 with progressive earliest-boot ramoops markers',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'markers': MARKERS,
        'text_offset': 0x80000,
        'image_size': struct.unpack_from('<Q', raw, 16)[0],
        'kernel_size': len(raw),
        'embedded_dtb_sha256': b.sha(dtb),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (image, dtb, package)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(out, flush=True)


if __name__ == '__main__':
    main()
