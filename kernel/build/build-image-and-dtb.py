#!/usr/bin/env python3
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
