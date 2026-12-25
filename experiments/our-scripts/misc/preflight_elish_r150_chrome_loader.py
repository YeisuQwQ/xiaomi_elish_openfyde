import re
import subprocess
import sys
from pathlib import Path


REFERENCE = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs')


def main():
    if len(sys.argv) < 2:
        raise SystemExit('Usage: preflight_elish_r150_chrome_loader.py STAGE_DIR [REFERENCE_ROOTFS]')
    stage = Path(sys.argv[1]).resolve(strict=True)
    rootfs = Path(sys.argv[2]).resolve(strict=True) if len(sys.argv) > 2 else REFERENCE
    loader = rootfs / 'lib64/ld-linux-aarch64.so.1'
    search = ':'.join(map(str, (stage, rootfs / 'lib64', rootfs / 'usr/lib64', rootfs / 'opt/google/chrome')))
    names = ('chrome', 'chrome_crashpad_handler', 'mojo_proxy')
    found = 0
    for name in names:
        path = stage / name
        if not path.is_file():
            continue
        found += 1
        cmd = ['qemu-aarch64', '-cpu', 'cortex-a76', '-L', str(rootfs), '-E', 'LD_WARN=yes',
               '-E', 'LD_BIND_NOW=1', str(loader), '--inhibit-cache', '--list', '--library-path', search, str(path)]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              errors='replace', timeout=180)
        (stage.parent / f'{name}-loader.log').write_text(proc.stdout)
        bad = re.search(r'not found|undefined symbol|cannot open|cannot load', proc.stdout, re.I)
        print(f'{name}: exit={proc.returncode} bad={bool(bad)}')
        if proc.returncode != 0 or bad:
            print(proc.stdout[-4000:])
            return 1
    if not found:
        raise SystemExit('No staged ELF executables found')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
