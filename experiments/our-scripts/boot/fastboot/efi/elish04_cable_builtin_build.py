import gzip
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c


WORK = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55')
SRC = WORK/'linux-src'
DTB_SOURCE = c.BASE/'fastboot-stage0-recovery-log-o2r4fzyg/elish-csot-stage0.dtb'
DTB_SHA = '2735da089dbd99253b7e3ae8c6b2e6f1938af3087d69bcc1e288896b6b8fa9f0'
OUT = c.BASE/('fastboot-stage0-builtin-'+tempfile._get_candidate_names().__next__())
BUILD = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
MARKER = 'elish04,ram-diagnostic'
VALUE = 'c04-cable-stage0'


def patch_setup():
    path = SRC/'arch/arm64/kernel/setup.c'
    text = path.read_text()
    if 'elish04_select_fdt' in text:
        raise RuntimeError('builtin fallback already present')
    anchor = 'static void __init setup_machine_fdt(phys_addr_t dt_phys)'
    function = '\n'.join([
        'extern char __elish_dtb[];',
        '',
        'static phys_addr_t __init elish04_select_fdt(phys_addr_t dt_phys)',
        '{',
        '\tint size = 0;',
        '\tvoid *dt_virt = fixmap_remap_fdt(dt_phys, &size, PAGE_KERNEL);',
        '\tif (dt_virt) {',
        '\t\tint offset = fdt_path_offset(dt_virt, "/");',
        '\t\tint len = 0;',
        '\t\tconst char *mark = offset >= 0 ? fdt_getprop(dt_virt, offset, "elish04,ram-diagnostic", &len) : NULL;',
        '\t\tif (mark && len == sizeof("c04-cable-stage0") && !memcmp(mark, "c04-cable-stage0", len))',
        '\t\t\treturn dt_phys;',
        '\t}',
        '\tpr_notice("ELISH04-CABLE using embedded CSOT DTB\\n");',
        '\treturn __pa_symbol(__elish_dtb);',
        '}',
        '',
    ])
    if text.count(anchor) != 1:
        raise RuntimeError('unexpected setup.c anchor')
    text = text.replace(anchor, function+anchor)
    call = '\tsetup_machine_fdt(__fdt_pointer);'
    if text.count(call) != 1:
        raise RuntimeError('unexpected setup_arch call')
    text = text.replace(call, '\t__fdt_pointer = elish04_select_fdt(__fdt_pointer);\n'+call)
    path.write_text(text)


def patch_embed():
    dtb_dir = SRC/'arch/arm64/boot/dts/qcom'
    dtb_dir.mkdir(parents=True, exist_ok=True)
    target = dtb_dir/'elish-csot-stage0.dtb'
    shutil.copyfile(DTB_SOURCE, target)
    b.pin(target, DTB_SHA)
    asm = SRC/'arch/arm64/kernel/elish_dtb.S'
    asm.write_text('\n'.join([
        '.section .rodata',
        '.balign 8',
        '.global __elish_dtb',
        '__elish_dtb:',
        '.incbin "arch/arm64/boot/dts/qcom/elish-csot-stage0.dtb"',
        '',
    ]))
    mk = SRC/'arch/arm64/kernel/Makefile'
    text = mk.read_text()
    if 'elish_dtb.o' not in text:
        text += '\nobj-y += elish_dtb.o\n'
        mk.write_text(text)


def main():
    b.require(SRC.resolve(strict=True) == SRC and SRC.is_dir(), 'work tree missing')
    b.require(DTB_SOURCE.is_file() and hashlib.sha256(DTB_SOURCE.read_bytes()).hexdigest() == DTB_SHA, 'dtb mismatch')
    b.require(not OUT.exists(), OUT)
    OUT.mkdir()
    patch_embed()
    patch_setup()
    env = {**os.environ, 'LC_ALL': 'C'}
    for name in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(name, None)
    log = OUT/'build.log'
    with log.open('w') as f:
        subprocess.run([*BUILD, '-j4', 'Image'], cwd=SRC, env=env, stdin=subprocess.DEVNULL,
                       stdout=f, stderr=subprocess.STDOUT, check=True, timeout=7200)
    image = OUT/'Image-stage0-builtin'
    shutil.copyfile(SRC/'arch/arm64/boot/Image', image)
    dtb = OUT/'elish-csot-stage0.dtb'
    shutil.copyfile(DTB_SOURCE, dtb)
    raw = image.read_bytes()
    tree = dtb.read_bytes()
    b.require(raw.count(tree) == 1, 'embedded DTB not found exactly once in Image')
    nm = subprocess.check_output(['aarch64-linux-gnu-nm', '-n', str(SRC/'vmlinux')], text=True, timeout=30)
    symbols = [line for line in nm.splitlines() if '__elish_dtb' in line]
    b.require(symbols, 'missing __elish_dtb symbol')
    (OUT/'symbols.txt').write_text('\n'.join(symbols)+'\n')
    f = c.pack(OUT, image, dtb)
    manifest = {
        'scope': 'temporary Fastboot stage-0 with embedded CSOT DTB fallback',
        'real_device_tested': False,
        'authorized_to_flash': False,
        'build_root': str(WORK),
        'kernel_git': c.GIT,
        'config_sha256': b.sha(SRC/'.config'),
        'forced_cmdline': c.CMDLINE,
        'storage_drivers_disabled_in_config': list(c.BLOCK_OFF),
        'embedded_dtb_sha256': b.sha(dtb),
        'embedded_dtb_occurrences_in_image': raw.count(tree),
        'dtb_fallback': 'use embedded CSOT DTB when passed FDT lacks elish04,ram-diagnostic marker',
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (image, dtb, f)},
    }
    (OUT/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print(OUT, flush=True)


if __name__ == '__main__':
    main()
