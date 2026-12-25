#!/usr/bin/env python3
"""Build kernel modules and package lib/modules into a tar.zst archive."""
from pathlib import Path
import argparse, os, subprocess as sp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='Configured and built kernel source tree')
    parser.add_argument('--out', type=Path, required=True, help='Output directory for staging and modules.tar.zst')
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 8)
    args = parser.parse_args()
    source = str(args.source.resolve())
    out = args.out.resolve()
    env = {**os.environ, 'LC_ALL': 'C'}
    for key in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
        env.pop(key, None)
    make_flags = ['ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']

    kver = sp.run(['make', *make_flags, '-s', 'kernelrelease'], cwd=source, env=env, check=True, capture_output=True, text=True).stdout.strip()
    staging = out / 'modules-staging'
    staging.mkdir(parents=True, exist_ok=True)
    sp.run(['make', *make_flags, f'-j{args.jobs}', 'modules'], cwd=source, env=env, check=True, timeout=3600)
    sp.run(['make', *make_flags, f'-j{args.jobs}', f'INSTALL_MOD_PATH={staging}', 'modules_install'], cwd=source, env=env, check=True, timeout=600)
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
