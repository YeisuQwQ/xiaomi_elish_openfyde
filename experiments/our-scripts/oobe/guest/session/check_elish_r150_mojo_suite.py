import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from elftools.common.exceptions import ELFError
from elftools.elf.elffile import ELFFile


BUILD = Path('/mnt/elish-r150-build/r150')
REF = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs')
DSOS = ('libbase-core.so', 'libbase-crypto.so', 'libbase-dbus.so', 'libbase-policy.so', 'libmojo.so')
VISIBLE = {'STV_DEFAULT', 'STV_PROTECTED'}
EXPORTS = {'STB_GLOBAL', 'STB_WEAK', 'STB_LOOS'}
FLAGGED = re.compile(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|ldapr|xpaci|xpacd)\w*\b', re.M)


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def elf(path):
    with path.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            return None
        stream.seek(0)
        file = ELFFile(stream)
        if file['e_machine'] != 'EM_AARCH64':
            return None
        dyn = file.get_section_by_name('.dynamic')
        syms = file.get_section_by_name('.dynsym')
        if not dyn or not syms:
            return None
        entry = {'soname': None, 'needed': set(), 'path_tags': set(), 'odr': {}, 'imports': set()}
        for tag in dyn.iter_tags():
            kind = tag.entry.d_tag
            if kind == 'DT_SONAME':
                entry['soname'] = tag.soname
            elif kind == 'DT_NEEDED':
                entry['needed'].add(tag.needed)
            elif kind in ('DT_RPATH', 'DT_RUNPATH'):
                entry['path_tags'].add(kind)
        versym = file.get_section_by_name('.gnu.version')
        verdef = file.get_section_by_name('.gnu.version_d')
        verneed = file.get_section_by_name('.gnu.version_r')
        definitions = {}
        dependencies = {}
        if verdef:
            for version, names in verdef.iter_versions():
                definitions[version['vd_ndx'] & 0x7fff] = next(names).name
        if verneed:
            for _, names in verneed.iter_versions():
                for version in names:
                    dependencies[version['vna_other'] & 0x7fff] = version.name
        for index, sym in enumerate(syms.iter_symbols()):
            name = sym.name
            bind = sym['st_info']['bind']
            if not name or bind not in EXPORTS:
                continue
            key = versym.get_symbol(index).entry['ndx'] if versym else None
            number = key & 0x7fff if isinstance(key, int) else 0
            if sym['st_shndx'] == 'SHN_UNDEF':
                if bind != 'STB_WEAK':
                    entry['imports'].add((name, dependencies.get(number, '')))
            elif sym['st_other']['visibility'] in VISIBLE:
                t = sym['st_info']['type']
                t = 'STT_FUNC' if t == 'STT_LOOS' else t
                shape = (t, sym['st_size'] if t in ('STT_OBJECT', 'STT_TLS') else None)
                entry['odr'].setdefault((name, definitions.get(number, '')), set()).add(shape)
                if isinstance(key, int) and not key & 0x8000:
                    entry['odr'].setdefault((name, ''), set()).add(shape)
        return entry


def label(symbol):
    return '@'.join(symbol) if symbol[1] else symbol[0]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--allow-unbuilt', action='store_true')
    args = parser.parse_args()
    work = args.work.resolve(strict=True)
    verify(work.parent == BUILD and work.name.startswith('libchrome-sdk.'), 'Expected the isolated libchrome work')
    directory = work / 'out/aarch64/lib'
    summary = {}
    missing = {}
    unbuilt = []
    changed_deps = {}
    for name in DSOS:
        path = directory / name
        if args.allow_unbuilt and not path.is_file():
            unbuilt.append(name)
            continue
        data = elf(path)
        old = elf(REF / 'usr/lib64' / name)
        verify(data and old and data['soname'] == old['soname'] == name and not data['path_tags'], name)
        absent = {sym for sym, shape in old['odr'].items() if not shape <= data['odr'].get(sym, set())}
        new = sorted(data['needed'] - old['needed'])
        if new:
            changed_deps[name] = new
        missing[name] = absent
        asm = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', str(path)], text=True)
        hits = FLAGGED.findall(asm)
        summary[name] = {'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'export_count': len(data['odr']),
                         'missing_or_changed': sorted(map(label, absent)), 'added_needed': new, 'isa_flags': len(hits),
                         'flagged_instruction_examples': hits[:10], 'needed': sorted(data['needed'])}
        print(f'{name}: {len(absent)} original export shapes absent; {len(hits)} flagged instructions', flush=True)

    verify('libmojo.so' in summary and 'libbase-core.so' in summary and 'libbase-crypto.so' in summary,
           'Missing the required Mojo and base runtime cohort')
    affected = {}
    indirect = {}
    count = 0
    for folder in ('bin', 'sbin', 'lib', 'lib64', 'usr/bin', 'usr/sbin', 'usr/lib', 'usr/lib64', 'usr/libexec', 'opt'):
        if (REF / folder).is_symlink():
            continue
        for root, dirs, files in os.walk(REF / folder):
            dirs.sort()
            for filename in sorted(files):
                path = Path(root) / filename
                if path.is_symlink() or not path.is_file() or path.name in DSOS:
                    continue
                try:
                    data = elf(path)
                except (OSError, ValueError, ELFError):
                    continue
                if not data:
                    continue
                relevant = data['needed'] & set(DSOS)
                count += bool(relevant)
                hits = {name: sorted(map(label, data['imports'] & missing[name])) for name in relevant & missing.keys()
                        if data['imports'] & missing[name]}
                maybe = {name: sorted(map(label, data['imports'] & missing[name])) for name in missing.keys() - relevant
                         if data['imports'] & missing[name]}
                if hits:
                    affected[str(path.relative_to(REF))] = hits
                if maybe:
                    indirect[str(path.relative_to(REF))] = maybe
    report = {'libraries': summary, 'unbuilt_libraries': unbuilt, 'direct_consumers_checked': count,
              'possibly_unresolved_direct': affected, 'possibly_unresolved_indirect': indirect,
              'added_dependencies': changed_deps}
    with args.report.open('x', encoding='utf-8') as output:
        output.write(json.dumps(report, indent=2) + '\n')
    for name, hits in sorted(affected.items())[:10]:
        print(name, hits, flush=True)
    print(f'Read-only ABI report, direct consumers {count}: {args.report}', flush=True)
    return int(bool(affected or unbuilt or changed_deps or any(p['isa_flags'] for p in summary.values())))


if __name__ == '__main__':
    raise SystemExit(main())
