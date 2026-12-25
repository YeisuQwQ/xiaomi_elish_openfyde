import json
import os
import stat
import sys
from pathlib import Path

from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile


NAMES = {'__udivmodti4', '__udivti3'}
SCAN = ('bin', 'sbin', 'lib', 'lib64', 'usr/bin', 'usr/sbin', 'usr/lib', 'usr/lib64', 'usr/libexec', 'opt')


def elf_refs(path):
    with path.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            return False, []
        stream.seek(0)
        elf = ELFFile(stream)
        if elf['e_machine'] != 'EM_AARCH64':
            return False, []
        strings = elf.get_section_by_name('.dynstr')
        dynsym = elf.get_section_by_name('.dynsym')
        if strings is None or dynsym is None:
            return False, []
        data = strings.data()
        if not any(name.encode() + b'\x00' in data for name in NAMES):
            return True, []
        imports = [{'symbol': sym.name, 'binding': sym['st_info']['bind']}
                   for sym in dynsym.iter_symbols()
                   if sym.name in NAMES and sym['st_shndx'] == 'SHN_UNDEF']
        return True, imports


def main():
    root, stage = (Path(s).resolve(strict=True) for s in sys.argv[1:])
    roots = [p for name in SCAN if (p := root / name).is_dir() and not p.is_symlink()]
    roots.append(stage)
    scanned, visited, errors, users = 0, set(), [], {}
    for scan in roots:
        for directory, dirs, files in os.walk(scan, onerror=lambda exc: errors.append(str(exc))):
            dirs.sort()
            for name in sorted(files):
                path = Path(directory) / name
                try:
                    st = path.lstat()
                    key = st.st_dev, st.st_ino
                    if not stat.S_ISREG(st.st_mode) or key in visited:
                        continue
                    visited.add(key)
                    is_elf, imports = elf_refs(path)
                except (OSError, ELFError) as exc:
                    errors.append(f'{path}: {exc}')
                    continue
                scanned += is_elf
                if imports:
                    users[str(path)] = imports
    report = {'reference_root': str(root), 'stage': str(stage), 'symbols': sorted(NAMES),
              'dynamic_aarch64_files': scanned, 'importers': users, 'skipped': errors}
    result = stage.parent / 'cairo-helper-imports.json'
    result.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(f'{scanned} dynamic AArch64 files checked; {len(users)} helper importers; {len(errors)} skipped; {result}', flush=True)
    if users:
        print(json.dumps(users, indent=2), flush=True)
    return bool(users)


if __name__ == '__main__':
    raise SystemExit(main())
