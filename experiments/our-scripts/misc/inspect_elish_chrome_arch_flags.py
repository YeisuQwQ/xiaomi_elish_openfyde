import collections
import re
import sys
from pathlib import Path


ARCH_FLAGS = re.compile(rb'(?<!\S)-(?:m(?:arch|cpu|tune|fpu|attr)=\S+|m(?:crc|no-crc|outline-atomics|no-outline-atomics))(?=\s|$)')
TARGET = b'--target=aarch64-cros-linux-gnu'
SOURCE = re.compile(rb'(?:^|\s)-c\s+(\S+)', re.A)
HINTS = ('dotprod', 'i8mm', 'sve', 'sme', 'crypto', 'armv9')


def main():
    groups = collections.Counter()
    examples = {}
    baselines = {b'-march=armv8.2-a+norcpc', b'-mcpu=generic'}
    with Path(sys.argv[1]).open('rb') as stream:
        for line in stream:
            if TARGET not in line or b' -c ' not in line:
                continue
            src = SOURCE.search(line)
            if not src:
                continue
            name = src.group(1).decode('utf-8', 'surrogateescape')
            flags = tuple(f.strip().decode('ascii', 'replace') for f in ARCH_FLAGS.findall(line) if f.strip() not in baselines)
            if not flags:
                continue
            parts = Path(name.lstrip('./')).parts
            group = ('/'.join(parts[:2] if parts[:1] == ('third_party',) else parts[:1]), flags)
            groups[group] += 1
            examples.setdefault(group, name)
    for group, count in sorted(groups.items()):
        print(count, group[0], group[1], examples[group])
    print('Optional instruction-set flag groups:', sum(any(hint in flag for flag in group[1] for hint in HINTS) for group in groups))


if __name__ == '__main__':
    main()
