from pathlib import Path
import shutil, re

REPO = Path('/mnt/e/AI2/xiaomi_elish_openfyde')

# 1. Remove old script that had broken local path references (tools/pack/build-pure-disk-kernel.py, merge-7.3.8-boot.py, build-ufs-modules.py duplicates)
for rel in ('tools/pack/build-pure-disk-kernel.py', 'tools/pack/merge-7.3.8-boot.py', 'tools/pack/build-ufs-modules.py', 'tools/pack/verify-7.3.8-patches.py'):
    p = REPO / rel
    if p.exists():
        p.unlink()

# 2. Write clean, parameterized kernel build script that uses kernel/configs/defconfig-elish-7.3.8.config (proven on clean build)
write_p = REPO / 'kernel/build/build-image-and-dtb.py'
write_p.write_text('''#!/usr/bin/env python3
"""Build verified Linux 7.3.8 elish kernel Image and DTBs from clean sources."""
from pathlib import Path
import argparse, os, shutil, subprocess as sp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Path to Linux 7.3.8 source tree (e.g. unpacked tar)')
    parser.add_argument('--apply-patches', action='store_true', help='Apply kernel/patches/series patches before building')
    parser.add_argument('--config', type=Path, default=None, help='Kernel config (defaults to kernel/configs/defconfig-elish-7.3.8.config)')
    parser.add_argument('--out', type=Path, default=None, help='Copy built Image, DTBs and config into this output directory')
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 8)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    source = args.source.resolve()
    if not (source / 'Makefile').is_file():
        raise SystemExit(f'Kernel source not found: {source}')
    note = source / 'arch/arm64/tools/syscall_64.tbl'
    if not note.exists():
        raise SystemExit(
            f'{note} is missing or is a broken symlink. '
            'Extract the kernel tar archive with system `tar -xf` (not Python tarfile on Windows) so symlinks are preserved.'
        )

    env = {**os.environ, 'LC_ALL': 'C'}
    for key in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(key, None)
    make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']

    if args.apply_patches:
        series = (root / 'kernel/patches/series').read_text(encoding='utf-8').splitlines()
        for name in series:
            name = name.strip()
            if not name:
                continue
            patch = root / 'kernel/patches' / name
            if sp.run(['git', 'apply', '-R', '--check', str(patch)], cwd=source, env=env, capture_output=True).returncode == 0:
                print(f'Patch already applied: {name}')
                continue
            sp.run(['git', 'apply', '--check', str(patch)], cwd=source, env=env, check=True)
            sp.run(['git', 'apply', str(patch)], cwd=source, env=env, check=True)
            print(f'Applied {name}')

    for dts in ('sm8250-xiaomi-elish-common.dtsi', 'sm8250-xiaomi-elish-csot.dts', 'sm8250-xiaomi-elish-boe.dts'):
        src_dts = root / 'kernel/dts' / dts
        if src_dts.is_file():
            shutil.copyfile(src_dts, source / 'arch/arm64/boot/dts/qcom' / dts)

    config = (args.config or (root / 'kernel/configs/defconfig-elish-7.3.8.config')).resolve()
    shutil.copyfile(config, source / '.config')
    sp.run(make_base + ['olddefconfig'], cwd=source, env=env, check=True, timeout=180)
    # Relative DTB targets (relative to arch/arm64/boot/dts/) as required by Linux 7.3 Kbuild
    targets = ['Image', 'qcom/sm8250-xiaomi-elish-csot.dtb', 'qcom/sm8250-xiaomi-elish-boe.dtb']
    sp.run(make_base + [f'-j{args.jobs}', *targets], cwd=source, env=env, check=True, timeout=3600)

    image = source / 'arch/arm64/boot/Image'
    if not image.is_file() or image.read_bytes()[56:60] != b'ARMd':
        raise SystemExit('Built Image missing or invalid ARM64 magic')
    csot = source / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-csot.dtb'
    boe = source / 'arch/arm64/boot/dts/qcom/sm8250-xiaomi-elish-boe.dtb'
    print(f'Built Image: {image} ({image.stat().st_size} bytes, ARMd magic OK)')
    print(f'Built CSOT DTB: {csot} ({csot.stat().st_size} bytes)')
    print(f'Built BOE DTB: {boe} ({boe.stat().st_size} bytes)')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for f in (image, csot, boe, source / '.config'):
            shutil.copyfile(f, args.out / f.name)


if __name__ == '__main__':
    main()
''', encoding='utf-8', newline='\n')

# 3. Write clean UFS / modules build script
(REPO / 'kernel/build/build-ufs-modules.py').write_text('''#!/usr/bin/env python3
"""Build UFS and Wi-Fi kernel modules and package lib/modules into a tar.zst archive."""
from pathlib import Path
import argparse, os, shutil, subprocess as sp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Configured and built kernel source tree')
    parser.add_argument('--out', type=Path, required=True, help='Output directory for staging and modules.tar.zst')
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 8)
    args = parser.parse_args()
    source = args.source.resolve()
    out = args.out.resolve()
    env = {**os.environ, 'LC_ALL': 'C'}
    for key in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(key, None)
    make_base = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false', f'-j{args.jobs}']

    kver = sp.run([*make_base, '-s', 'kernelrelease'], cwd=source, env=env, check=True, capture_output=True, text=True).stdout.strip()
    staging = out / 'modules-staging'
    staging.mkdir(parents=True, exist_ok=True)
    sp.run(make_base + ['modules'], cwd=source, env=env, check=True, timeout=3600)
    sp.run([*make_base[:-2], f'-j{args.jobs}', f'INSTALL_MOD_PATH={staging}', 'modules_install'], cwd=source, env=env, check=True, timeout=600)
    for link in (staging / 'lib/modules' / kver / 'build', staging / 'lib/modules' / kver / 'source'):
        if link.exists() or link.is_symlink():
            link.unlink()
    sp.run(['depmod', '-b', str(staging), kver], check=True, timeout=120)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / 'modules.tar.zst'
    sp.run(['tar', '--zstd', '-cf', str(archive), '-C', str(staging / 'lib'), 'modules'], check=True, timeout=300)
    print(f'Packaged modules for {kver}: {archive}')


if __name__ == '__main__':
    main()
''', encoding='utf-8', newline='\n')

# 4. Clean v3 boot image packer (no hardcoded local paths; user supplies kernel Image and optional DTB ramdisk)
(REPO / 'tools/pack/pack-boot-image.py').write_text('''#!/usr/bin/env python3
"""Pack an Android boot image header v3 from a built kernel Image (no flashing performed)."""
from pathlib import Path
import argparse, hashlib, struct


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', type=Path, required=True, help='Kernel Image file (uncompressed Image with ARMd magic at offset 56)')
    parser.add_argument('--ramdisk', type=Path, help='Optional gzip cpio ramdisk (e.g. switch_root initramfs). Without ramdisk, kernel mounts root= directly.')
    parser.add_argument('--cmdline', default='root=/dev/sda36 rw rootwait rootfstype=ext4 init=/sbin/init console=tty0 console=ttyMSM0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0 raid=noautodetect')
    parser.add_argument('--out', type=Path, required=True, help='Output boot.img path')
    args = parser.parse_args()

    kimg = args.kernel.read_bytes()
    if len(kimg) < 64 or kimg[56:60] != b'ARMd':
        raise SystemExit('Kernel does not have ARM64 Image magic ARMd at offset 56')
    ramdisk = args.ramdisk.read_bytes() if args.ramdisk else b''

    # Android boot image header v3 (1580 bytes), page size 4096
    # os_version encoding: (major << 11) | (minor << 7) | patch, patch level 0 (matches verified Xiaomi ABL boots)
    os_version = (12 << 11) | (0 << 7) | 0
    header_size = 1580
    cmdline = args.cmdline.encode('utf-8')
    if len(cmdline) > 1535:
        raise SystemExit('cmdline exceeds 1535 bytes')
    header = struct.pack(
        '<8s4I4I32s1024s',
        b'ANDROID!',
        len(kimg),
        len(ramdisk),
        header_size,
        os_version,
        0, 0, 0, 0,
        b'elish-openfyde',
        cmdline,
    )
    assert len(header) == header_size, len(header)
    align = lambda b: b + b'\\x00' * ((-len(b)) % 4096)
    out = align(header) + align(kimg) + align(ramdisk)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(out)
    print(f'Packed boot image: {args.out} ({len(out)} bytes)')
    print(f'SHA256: {hashlib.sha256(out).hexdigest()}')


if __name__ == '__main__':
    main()
''', encoding='utf-8', newline='\n')

# Test pack-boot-image.py on the 7.3.0 ram boot kernel? Wait for new 7.3.8 Image, test after build finishes.
print('Updated kernel/build and tools/pack scripts cleanly.')
