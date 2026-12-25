import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile


FORMS = {
    'ldapr_w': ['ldapr w0, [x1]', 'ldapr w7, [x20]', 'ldapr w30, [sp]'],
    'ldapr_x': ['ldapr x0, [x1]', 'ldapr x7, [x20]', 'ldapr x30, [sp]'],
    'ldapurb': ['ldapurb w0, [x1, #2]', 'ldapurb w7, [x20, #-8]', 'ldapurb w30, [sp, #254]'],
    'ldapurh': ['ldapurh w0, [x1, #2]', 'ldapurh w7, [x20, #-8]', 'ldapurh w30, [sp, #254]'],
    'ldapur_w': ['ldapur w0, [x1, #2]', 'ldapur w7, [x20, #-8]', 'ldapur w30, [sp, #254]'],
    'ldapur_x': ['ldapur x0, [x1, #2]', 'ldapur x7, [x20, #-8]', 'ldapur x30, [sp, #254]'],
    'stlurb': ['stlurb w0, [x1, #2]', 'stlurb w7, [x20, #-8]', 'stlurb w30, [sp, #254]'],
    'stlurh': ['stlurh w0, [x1, #2]', 'stlurh w7, [x20, #-8]', 'stlurh w30, [sp, #254]'],
    'stlur_w': ['stlur w0, [x1, #2]', 'stlur w7, [x20, #-8]', 'stlur w30, [sp, #254]'],
    'stlur_x': ['stlur x0, [x1, #2]', 'stlur x7, [x20, #-8]', 'stlur x30, [sp, #254]'],
}


def patterns(clang):
    result = {}
    with tempfile.TemporaryDirectory(prefix='rcpc-patterns-') as directory:
        work = Path(directory)
        for name, instructions in FORMS.items():
            words = []
            for index, instruction in enumerate(instructions):
                obj = work / f'{name}-{index}.o'
                subprocess.run([str(clang), '--target=aarch64-cros-linux-gnu', '-march=armv9-a', '-c',
                                '-x', 'assembler', '-', '-o', str(obj)], input=(instruction + '\n').encode(),
                               check=True, timeout=30)
                with obj.open('rb') as stream:
                    text = ELFFile(stream).get_section_by_name('.text').data()
                if len(text) != 4:
                    raise RuntimeError(f'Unexpected encoding for {instruction}: {text.hex()}')
                words.append(struct.unpack('<I', text)[0])
            varying = 0
            for word in words[1:]:
                varying |= word ^ words[0]
            mask = (~varying) & 0xffffffff
            value = words[0] & mask
            result[name] = {'mask': mask, 'value': value, 'examples': words}
    return result


def regex_for(mask, value):
    pieces = []
    for shift in (0, 8, 16, 24):
        byte_mask = (mask >> shift) & 0xff
        byte_value = (value >> shift) & 0xff
        allowed = bytes(b for b in range(256) if (b & byte_mask) == byte_value)
        pieces.append(b'[' + b''.join(re.escape(bytes([b])) for b in allowed) + b']')
    return re.compile(b''.join(pieces))


def scan(path, compiled):
    hits = {}
    ascii_hits = {}
    sections = []
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        if elf.elfclass != 64 or elf['e_machine'] != 'EM_AARCH64':
            raise RuntimeError(f'Not an AArch64 ELF: {path}')
        for section in elf.iter_sections():
            if not (section['sh_flags'] & 4) or section['sh_type'] == 'SHT_NOBITS' or section['sh_size'] == 0:
                continue
            data = section.data()
            sections.append({'name': section.name, 'address': section['sh_addr'], 'size': len(data)})
            for name, regex in compiled.items():
                for match in regex.finditer(data):
                    if match.start() % 4:
                        continue
                    raw = data[match.start():match.start() + 4]
                    printable = all(0x20 <= byte <= 0x7e for byte in raw)
                    address = section['sh_addr'] + match.start()
                    target = ascii_hits if printable else hits
                    entry = target.setdefault(name, {'count': 0, 'examples': []})
                    entry['count'] += 1
                    if len(entry['examples']) < 12:
                        entry['examples'].append(hex(address))
    return {'path': str(path), 'sections': sections, 'hits': hits, 'ascii_hits': ascii_hits}


def main():
    if len(sys.argv) < 3:
        raise SystemExit('Usage: scan_elish_r150_rcpc.py CLANG FILE [FILE ...]')
    clang = Path(sys.argv[1])
    pats = patterns(clang)
    compiled = {name: regex_for(item['mask'], item['value']) for name, item in pats.items()}
    output = {'patterns': {name: {'mask': hex(item['mask']), 'value': hex(item['value'])}
                           for name, item in pats.items()}, 'files': []}
    for argument in sys.argv[2:]:
        result = scan(Path(argument), compiled)
        output['files'].append(result)
        total = sum(item['count'] for item in result['hits'].values())
        ascii_total = sum(item['count'] for item in result['ascii_hits'].values())
        print(f'{argument}: {total} RCpc candidate instruction(s), {ascii_total} printable-ASCII data match(es)', file=sys.stderr)
        for name, item in sorted(result['hits'].items()):
            print(f'  {name}: {item["count"]} e.g. {item["examples"]}', file=sys.stderr)
        for name, item in sorted(result['ascii_hits'].items()):
            print(f'  data {name}: {item["count"]} e.g. {item["examples"]}', file=sys.stderr)
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
