import gzip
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

WORK = cb.WORK


def write_embed_dtb(dtb_path):
    target = WORK/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
    shutil.copyfile(dtb_path, target)
    asm = WORK/'arch/arm64/kernel/elish_dtb.S'
    asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
    mk = WORK/'arch/arm64/kernel/Makefile'
    text = mk.read_text()
    if 'elish_dtb.o' not in text:
        mk.write_text(text + '\nobj-y += elish_dtb.o\n')


def build_variant(out_dir, name, dtb_for_image):
    out = out_dir/name
    out.mkdir(parents=True)
    write_embed_dtb(dtb_for_image)
    gz = cb.make_initramfs(out, out)
    env = {**os.environ, 'LC_ALL': 'C'}
    for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(k, None)
    b.run([WORK/'scripts/config', '--file', WORK/'.config', '--set-str', 'INITRAMFS_SOURCE', str(gz)], cwd=WORK)
    args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
    b.run([*args, 'olddefconfig'], cwd=WORK, env=env, log=out/'configure.log')
    with (out/'build.log').open('w') as f:
        subprocess.run([*args, '-j8', 'Image'], cwd=WORK, env=env, stdin=subprocess.DEVNULL,
                       stdout=f, stderr=subprocess.STDOUT, check=True, timeout=7200)
    img_path = out/'Image'
    shutil.copyfile(WORK/'arch/arm64/boot/Image', img_path)
    raw = img_path.read_bytes()
    dtb = Path(dtb_for_image).read_bytes()
    b.require(raw.count(dtb) == 1, 'embedded DTB occurrence mismatch')
    b.require(gz.read_bytes() in raw, 'built-in initramfs missing')

    rd = gz.read_bytes()
    header = struct.pack('<8s9I1536s', b'ANDROID!', len(raw), len(rd), 503318076, 1580,
                         0, 0, 0, 0, 3, c.CMDLINE.encode())
    align = lambda d: d + bytes(-len(d) % 4096)
    pkg = out/'elish04-embed-csot-TEMP-ONLY.img'
    with pkg.open('wb') as f:
        for d in (header, raw, rd):
            f.write(align(d))
    manifest = {
        'scope': f'embedded-DTB stage-0 variant: {name}',
        'real_device_tested': False, 'authorized_to_flash': False,
        'embedded_dtb_sha256': b.sha(dtb_for_image), 'ramdisk_sha256': b.sha(gz),
        'outputs': {p.name: {'bytes': p.stat().st_size, 'sha256': b.sha(p)} for p in (img_path, pkg, gz)},
    }
    (out/'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print('BUILT VARIANT', out, manifest['outputs'][pkg.name]['sha256'], flush=True)
    return img_path, pkg, manifest


def main():
    cb.restore_files()
    cb.patch_kernel()
    head = WORK/'arch/arm64/kernel/head.S'
    text = head.read_text()
    b.require(text.count('\tmov\tx21, x0') == 1, 'head.S x21 anchor')
    head.write_text(text.replace('\tmov\tx21, x0', '\tadr_l\tx21, __elish_dtb') + '\n.extern __elish_dtb\n')
    init_c = WORK/'arch/arm64/mm/init.c'
    it = init_c.read_text()
    anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
    b.require(it.count(anchor) == 1, 'init.c anchor')
    init_c.write_text(it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor))

    out_root = Path(tempfile.mkdtemp(prefix='embed-csot-', dir=c.BASE))
    print('OUT', out_root, flush=True)
    real_hybrid = out_root/'real-hybrid.dtb'
    cb.build_dtb(real_hybrid)
    real_img, real_pkg, real_manifest = build_variant(out_root, 'hardware-candidate', real_hybrid)

    fields, kdt, _ = boot_parts(real_pkg.read_bytes())
    b.require(kdt == real_img.read_bytes() and fields['cmdline'] == c.CMDLINE, 'real package v3 fields mismatch')
    work = Path(tempfile.mkdtemp(prefix='c04-mkb-embed.', dir=b.LAB))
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
    b.require(ctrl.read_bytes() == real_pkg.read_bytes(), 'AOSP mkbootimg rebuild mismatch')
    print('AOSP v3 rebuild byte-identical: PASS', real_pkg, flush=True)

    virt_dtb = out_root/'qemu-virt.dtb'
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    qenv = {**os.environ, 'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu'), 'HOME': str(work), 'TMPDIR': str(work)}
    b.run([b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', f'virt,gic-version=3,dumpdtb={virt_dtb}', '-m', '2816', '-serial', 'none'],
          env=qenv, timeout=60)
    b.require(virt_dtb.is_file(), 'failed to dump QEMU virt DTB')
    q_img, _, _ = build_variant(out_root, 'qemu-embedded-virt-test', virt_dtb)
    summary = {
        'hardware_candidate_image': str(real_img), 'hardware_candidate_pkg': str(real_pkg),
        'hardware_pkg_sha256': b.sha(real_pkg), 'hardware_pkg_bytes': real_pkg.stat().st_size,
        'embedded_hybrid_dtb_sha256': b.sha(real_hybrid),
        'qemu_test_image': str(q_img),
        'aosp_mkbootimg_identical': True,
    }
    (out_root/'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print('SUMMARY', json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
