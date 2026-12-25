import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_cable_build as c
import elish04_clean_build as cb
from elish04_userland_build import patch_head

WORK = cb.WORK


def build_once(out, name):
    env = {**os.environ, 'LC_ALL': 'C'}
    for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(k, None)
    args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
    init_input = out/'mesa.cpio.gz' if (out/'mesa.cpio.gz').is_file() else out/'slim.cpio.gz'
    b.run([WORK/'scripts/config', '--file', WORK/'.config', '--set-str', 'INITRAMFS_SOURCE', str(init_input)], cwd=WORK)
    b.run([*args, 'olddefconfig'], cwd=WORK, env=env, log=out/f'configure-{name}.log')
    with (out/f'build-{name}.log').open('w') as log:
        subprocess.run([*args, '-j8', 'Image'], cwd=WORK, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=7200)
    dest = out/f'Image-{name}'
    shutil.copyfile(WORK/'arch/arm64/boot/Image', dest)
    raw = dest.read_bytes()
    init_input = out/'mesa.cpio.gz' if (out/'mesa.cpio.gz').is_file() else out/'slim.cpio.gz'
    b.require(init_input.read_bytes() in raw, 'slim initramfs not embedded in ' + name)
    return dest


def main():
    out = Path(sys.argv[1]).resolve(strict=True)
    gz = out/'mesa.cpio.gz' if (out/'mesa.cpio.gz').is_file() else out/'slim.cpio.gz'
    b.require(gz.is_file() and gz.stat().st_size < 80000000, 'slim gz missing')
    cb.restore_files()
    cb.patch_kernel()
    patch_head()
    init_c = WORK/'arch/arm64/mm/init.c'
    it = init_c.read_text()
    anchor = '\t/*\n\t * Register the kernel text, kernel data, initrd, and initial'
    b.require(it.count(anchor) == 1, 'init.c anchor')
    init_c.write_text(it.replace(anchor, '\tmemblock_reserve(0xb0000000UL, 0x400000UL);\n\n' + anchor))
    dtb = WORK/'arch/arm64/boot/dts/qcom/elish-embed.dtb'
    asm = WORK/'arch/arm64/kernel/elish_dtb.S'
    hybrid = out/'hybrid.dtb'
    cb.build_dtb(hybrid)
    if (out/'USBNET_PERIPH').exists() or os.environ.get('ELISH_DRMODE_PERIPHERAL') == '1':
        subprocess.run(['fdtput', '-ts', str(hybrid), '/soc@0/usb@a6f8800/usb@a600000', 'dr_mode', 'peripheral'], check=True)
    shutil.copyfile(hybrid, dtb)
    asm.write_text('.section .rodata\n.balign 8\n.global __elish_dtb\n__elish_dtb:\n.incbin "arch/arm64/boot/dts/qcom/elish-embed.dtb"\n')
    mk = WORK/'arch/arm64/kernel/Makefile'
    if 'elish_dtb.o' not in mk.read_text():
        mk.write_text(mk.read_text() + '\nobj-y += elish_dtb.o\n')
    os.utime(asm, None)
    os.utime(dtb, None)
    hw = build_once(out, 'hardware')
    vdtb = out/'qemu-virt.dtb'
    lib = b.PREFIX/'usr/lib/x86_64-linux-gnu'
    qenv = {**os.environ, 'LC_ALL': 'C', 'HOME': str(out), 'TMPDIR': str(out),
            'LD_LIBRARY_PATH': str(lib), 'QEMU_MODULE_DIR': str(lib/'qemu')}
    b.run([b.QEMU, '-L', b.PREFIX/'usr/share/qemu', '-machine', f'virt,gic-version=3,dumpdtb={vdtb}',
           '-m', '2816', '-nodefaults', '-nic', 'none', '-serial', 'none'], env=qenv, timeout=60)
    shutil.copyfile(vdtb, dtb)
    os.utime(asm, None)
    os.utime(dtb, None)
    qimg = build_once(out, 'qemu')
    b.require(qimg.read_bytes() != hw.read_bytes(), 'qemu and hardware images identical')
    shutil.copyfile(hybrid, dtb)
    os.utime(asm, None)
    os.utime(dtb, None)
    hw2 = build_once(out, 'hardware')
    b.require(hw2.read_bytes() == hw.read_bytes(), 'hardware rebuild not deterministic')
    manifest = {'hardware_image': str(hw), 'hardware_sha256': b.sha(hw), 'hardware_bytes': hw.stat().st_size,
                'qemu_image': str(qimg), 'qemu_sha256': b.sha(qimg), 'qemu_bytes': qimg.stat().st_size,
                'ramdisk_sha256': b.sha(gz), 'ramdisk_bytes': gz.stat().st_size,
                'hybrid_dtb_sha256': b.sha(hybrid), 'real_device_tested': False}
    (out/'slim-kernel.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == '__main__':
    main()
