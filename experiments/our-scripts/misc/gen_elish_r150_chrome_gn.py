import os
import re
import sys


UNUSED_SDK_ARGS = frozenset(f'cros_nacl_helper_arm32_{name}' for name in ('ar', 'cc', 'cxx', 'ld', 'readelf', 'sysroot'))
ASSIGNMENT = re.compile(r'^\s*([A-Za-z_]\w*)\s*=')
STRING_ASSIGNMENT = re.compile(r'^\s*[A-Za-z_]\w*\s*=\s*"(?:[^"\\\r\n]|\\.)*"[ \t]*$')


def filter_sdk_args(text):
    retained = []
    removed = set()
    for row in text.splitlines(keepends=True):
        match = ASSIGNMENT.match(row)
        if not match or match[1] not in UNUSED_SDK_ARGS:
            retained.append(row)
            continue
        name = match[1]
        if name in removed or not STRING_ASSIGNMENT.fullmatch(row.rstrip('\r\n')):
            raise SystemExit(f'Unexpected format or repeated SDK argument: {name}')
        removed.add(name)
    return ''.join(retained), removed


def main():
    if len(sys.argv) != 3 or not os.environ.get('GN_ARGS'):
        raise SystemExit('Expected pinned GN executable, build directory, and SDK GN_ARGS')
    gn, out = sys.argv[1:]
    args, removed = filter_sdk_args(os.environ['GN_ARGS'])
    if removed:
        print('Omitting unused R150 SDK arguments: ' + ', '.join(sorted(removed)), flush=True)
    os.execv(gn, [gn, 'gen', out, '--fail-on-unused-args', f'--args={args}'])


if __name__ == '__main__':
    main()
