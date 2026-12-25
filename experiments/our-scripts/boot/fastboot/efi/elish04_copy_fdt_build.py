import json
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import elish04_build as b
import elish04_cable_build as c
import elish04_clean_build as cb
from elish04_cable_verify import boot_parts, STOCK_MKBOOTIMG
from elish04_csot_embed_build import build_variant, write_embed_dtb

WORK = cb.WORK


def patch_head_copy():
    head = WORK/'arch/arm64/kernel/head.S'
    text = head.read_text()
    b.require(text.count('\tmov\tx21, x0') == 1 and '__elish_dtb' not in text, 'head.S not pristine')
    repl = '\n'.join([
        '\tmov\tx21, x0',
        '\tadr_l\tx4, __elish_dtb',
        '\tldr\tw5, [x4, #4]',
        '\trev\tw5, w5',
        '\tmov\tx6, x21',
        '\tmov\tx7, x4',
        '1:',
        '\tldr\tx8, [x7], #8',
        '\tstr\tx8, [x6], #8',
        '\tsubs\tx5, x5, #8',
        '\tb.hi\t1b',
        '\tdmb\tsy',
    ]) + '\n'
    text = text.replace('\tmov\tx21, x0', repl)
    head.write_text(text + '\n.extern __elish_dtb\n')


def main():
    cb.restore_files()
    cb.patch_kernel()
    patch_head_copy()
    init_c = WORK/'arch/arm64/mm/init.c'
    it = init_c.read_text()
    anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
    b.require(it.count(anchor) == 1, 'init.c anchor')
    init_c.write_text(it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor))

    out_root = Path(tempfile.mkdtemp(prefix='copy-fdt-', dir=c.BASE))
    print('OUT', out_root, flush=True)
    real_hybrid = out_root/'real-hybrid.dtb'
    cb.build_dtb(real_hybrid)
    b.require(real_hybrid.stat().st_size < 900000, 'hybrid DTB larger than ABL FDT area')

    real_img, real_pkg, real_manifest = build_variant(out_root, 'hardware-candidate', real_hybrid)
    fields, kdt, _ = boot_parts(real_pkg.read_bytes())
    b.require(kdt == real_img.read_bytes() and fields['cmdline'] == c.CMDLINE, 'real package mismatch')

    work = Path(tempfile.mkdtemp(prefix='c04-mkb-copy.', dir=b.LAB))
    kf, rf = work/'k', work/'r'
    kf.write_bytes(real_img.read_bytes())
    rf.write_bytes((out_root/'hardware-candidate'/'stage0.cpio.gz').read_bytes())
    ctrl = work/'aosp.img'
    osv = 503318076
    ver, patch = osv >> 11, osv & 0x7ff
    year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
    b.run(['python3', '-B', STOCK_MKBOOTIMG, '--header_version', '3', '--kernel', kf, '--ramdisk', rf,
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', c.CMDLINE, '-o', ctrl], timeout=40)
    b.require(ctrl.read_bytes() == real_pkg.read_bytes(), 'AOSP mkbootimg mismatch')
    print('AOSP v3 rebuild byte-identical PASS', real_pkg, flush=True)

    virt_dtb = out_root/'qemu-virt.dtb'
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    qenv = {**os.environ, 'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu'), 'HOME': str(work), 'TMPDIR': str(work)}
    b.run([b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', f'virt,gic-version=3,dumpdtb={virt_dtb}',
           '-m', '2816', '-nodefaults', '-nic', 'none', '-serial', 'none'], env=qenv, timeout=60)
    q_img, _, _ = build_variant(out_root, 'qemu-embedded-virt-test', virt_dtb)

    summary = {
        'hardware_candidate_image': str(real_img), 'hardware_candidate_pkg': str(real_pkg),
        'hardware_pkg_sha256': b.sha(real_pkg), 'hardware_pkg_bytes': real_pkg.stat().st_size,
        'embedded_hybrid_dtb_sha256': b.sha(real_hybrid), 'embedded_hybrid_dtb_bytes': real_hybrid.stat().st_size,
        'qemu_test_image': str(q_img), 'qemu_virt_dtb': str(virt_dtb),
        'aosp_mkbootimg_identical': True,
    }
    (out_root/'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('SUMMARY', json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
