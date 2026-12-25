import gzip
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_cable_build as c
import elish04_clean_build as cb
from elish04_cable_verify import STOCK_MKBOOTIMG

WORK = cb.WORK
TREE = b.LAB/'c04-build.ips_8n65/tree'
INC = b.LAB.parent/'native-d-build/sdk/extracted/sysroot/usr/include'


def compile_init(dst):
    b.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-march=armv8.2-a+norcpc', '-Wall', '-Wextra', '-Werror',
           '-fstack-protector-strong', '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-s',
           '-I', INC/'libdrm', b.TOOLS/'elish04_userland_init.c', '-o', dst],
          log=dst.parent/'compile-userland-init.log')
    b.require(not b.elf_deps(dst), 'new init not static')


def record(ino, name, mode, data=b'', rdev=(0, 0)):
    raw = name.encode('ascii') + b'\0'
    words = (ino, mode, 0, 0, 2 if mode & 0o170000 == 0o040000 else 1, 0, len(data), 0, 0, *rdev, len(raw), 0)
    header = ('070701' + ''.join(f'{w:08x}' for w in words)).encode('ascii') + raw
    return header + bytes((-len(header)) % 4) + data + bytes((-len(data)) % 4)


def make_cpio(out, new_init, source_tree):
    ino = 1
    data = bytearray()
    seen = set()
    [seen.add(p) for p in ('.',)]

    def add(name, mode):
        nonlocal ino
        if name in seen or name == '.':
            return
        ino += 1
        data.extend(record(ino, name, mode))

    entries = sorted(source_tree.rglob('*'), key=lambda p: str(p.relative_to(source_tree)))
    for path in entries:
        rel = str(path.relative_to(source_tree))
        if rel == 'sbin/init':
            continue
        parts = rel.split('/')
        parent = ''
        for part in parts[:-1]:
            parent = (parent + '/' + part).lstrip('/')
            if parent not in seen:
                seen.add(parent)
                ino += 1
                data.extend(record(ino, parent, 0o40755))
        if path.is_symlink():
            seen.add(rel)
            ino += 1
            data.extend(record(ino, rel, 0o120777, os.readlink(path).encode()))
        elif path.is_dir():
            seen.add(rel)
            ino += 1
            data.extend(record(ino, rel, 0o40755))
        else:
            seen.add(rel)
            ino += 1
            data.extend(record(ino, rel, 0o100000 | (path.stat().st_mode & 0o7777), path.read_bytes()))
    seen.add('sbin')
    if 'sbin' not in seen:
        pass
    ino += 1
    data.extend(record(ino, 'sbin/init', 0o100755, new_init.read_bytes()))
    if 'init' not in seen:
        ino += 1
        data.extend(record(ino, 'init', 0o120777, b'sbin/init'))
    ino += 1
    data.extend(record(ino, 'TRAILER!!!', 0))
    data.extend(bytes(-len(data) % 512))
    raw = bytes(data)
    out.write_bytes(raw)
    return len(raw)


def build_image(out, gz):
    env = {**os.environ, 'LC_ALL': 'C'}
    for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(k, None)
    args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
    b.run([WORK/'scripts/config', '--file', WORK/'.config', '--set-str', 'INITRAMFS_SOURCE', str(gz)], cwd=WORK)
    b.run([*args, 'olddefconfig'], cwd=WORK, env=env, log=out/'configure.log')
    cfg = c.cfg((WORK/'.config').read_text())
    for k in ('CMDLINE_FORCE', 'INITRAMFS_FORCE', 'RD_GZIP', 'RD_ZSTD'):
        b.require(cfg.get(k) == 'y', 'config guard ' + k)
    for k in ('SCSI_UFSHCD', 'MMC', 'USB_STORAGE', 'USB_UAS', 'BLK_DEV_NVME', 'BLK_DEV_RAM'):
        b.require(cfg.get(k, 'n') == 'n', 'block driver enabled ' + k)
    b.require(cfg.get('CMDLINE') == json.dumps(c.CMDLINE), 'cmdline mismatch')
    with (out/'build.log').open('w') as log:
        subprocess.run([*args, '-j8', 'Image'], cwd=WORK, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=7200)
    img = out/'Image-userland'
    shutil.copyfile(WORK/'arch/arm64/boot/Image', img)
    raw = img.read_bytes()
    gzb = gz.read_bytes()
    b.require(gzb in raw, 'compressed initramfs not embedded')
    return img


def patch_head():
    head = WORK/'arch/arm64/kernel/head.S'
    text = head.read_text()
    b.require(text.count('\tmov\tx21, x0') == 1 and '__elish_dtb' not in text, 'head.S not pristine')
    b.require(text.count('\tadr_l\tx4, __elish_dtb') == 0, 'head.S already patched')
    old = '\tmov\tx21, x0'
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
    ])
    head.write_text(text.replace(old, repl) + '\n.extern __elish_dtb\n')


def main():
    cb.restore_files()
    patch_head()
    init_c = WORK/'arch/arm64/mm/init.c'
    it = init_c.read_text()
    anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
    b.require(it.count(anchor) == 1, 'init.c anchor')
    init_c.write_text(it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor))
    dtb = WORK/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
    hybrid_tmp = Path(tempfile.mkdtemp(prefix='ul-dtb-', dir=c.BASE))/'real-hybrid.dtb'
    cb.build_dtb(hybrid_tmp)
    shutil.copyfile(hybrid_tmp, dtb)
    asm = WORK/'arch/arm64/kernel/elish_dtb.S'
    asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
    mk = WORK/'arch/arm64/kernel/Makefile'
    text = mk.read_text()
    if 'elish_dtb.o' not in text:
        mk.write_text(text + '\nobj-y += elish_dtb.o\n')

    out = Path(tempfile.mkdtemp(prefix='userland-diag-', dir=c.BASE))
    print('OUT', out, flush=True)
    new_init = out/'init-userland'
    compile_init(new_init)
    cpio = out/'userland.cpio'
    n = make_cpio(cpio, new_init, TREE)
    print('CPIO', n, flush=True)
    gz = out/'userland.cpio.gz'
    gz.write_bytes(gzip.compress(cpio.read_bytes(), compresslevel=3, mtime=0))
    print('GZ', gz.stat().st_size, flush=True)
    img = build_image(out, gz)

    vdtb = out/'qemu-virt.dtb'
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    qenv = {**os.environ, 'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu'), 'HOME': str(out), 'TMPDIR': str(out)}
    b.run([b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', f'virt,gic-version=3,dumpdtb={vdtb}',
           '-m', '2816', '-nodefaults', '-nic', 'none', '-serial', 'none'], env=qenv, timeout=60)
    b.require(vdtb.is_file(), 'failed to dump virt dtb')
    b.run(['cp', vdtb, dtb], timeout=30)
    os.utime(asm, None)
    os.utime(dtb, None)
    build_image(out, gz)
    qimg = out/'Image-userland-qemu'
    shutil.copyfile(WORK/'arch/arm64/boot/Image', qimg)
    b.run(['cp', hybrid_tmp, dtb], timeout=30)
    os.utime(asm, None)
    os.utime(dtb, None)
    build_image(out, gz)
    b.require((out/'Image-userland').read_bytes() == (WORK/'arch/arm64/boot/Image').read_bytes(), 'hardware image not rebuilt')
    b.require(qimg.read_bytes() != img.read_bytes(), 'qemu image identical to hardware image')

    fields = {'kernel': len(img.read_bytes()), 'dtb_sha256': b.sha(dtb), 'cpio_sha256': b.sha(cpio),
              'gz_sha256': b.sha(gz), 'image_sha256': b.sha(img), 'bytes': img.stat().st_size,
              'qemu_image_sha256': b.sha(qimg), 'qemu_bytes': qimg.stat().st_size,
              'real_device_tested': False, 'authorized_to_flash': False}
    (out/'manifest.json').write_text(json.dumps(fields, indent=2) + '\n')
    print(json.dumps(fields, indent=2), flush=True)


if __name__ == '__main__':
    main()
