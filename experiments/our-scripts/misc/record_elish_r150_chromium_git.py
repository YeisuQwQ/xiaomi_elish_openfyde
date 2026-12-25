import os
import hashlib
import stat
import subprocess
from pathlib import Path


BASE = Path('/mnt/elish-r150-build/r150')
SRC = BASE / 'chrome/src'
PIN = 'ecc01deb9f16701663d9e1874aeca96216406b5b'


def main():
    env = {**os.environ, 'GIT_NO_LAZY_FETCH': '1'}
    git = ['git', '-C', str(SRC)]
    tree = subprocess.check_output([*git, 'ls-tree', '-r', '-z', PIN], env=env)
    receipt = BASE / 'chromium-snapshot.N1N49hfM/PINNED-SOURCE-TREE'
    if not receipt.is_file() or receipt.read_text().splitlines()[:2] != [PIN, 'files=496953']:
        receipts = sorted(BASE.glob('chromium-snapshot.*/PINNED-SOURCE-TREE'))
        if not any(p.read_text().splitlines()[:2] == [PIN, 'files=496953'] for p in receipts):
            raise SystemExit('Original full snapshot receipt missing')
    files = []
    for record in tree.split(b'\0'):
        if not record:
            continue
        left, name = record.split(b'\t', 1)
        mode, kind, blob = left.split()
        if kind == b'blob':
            files.append((name, mode, blob))
    expected = {entry[2] for entry in files}

    def objects():
        data = subprocess.check_output([*git, 'cat-file', '--batch-all-objects', '--unordered',
                                        '--batch-check=%(objectname) %(objecttype)'], env=env)
        return {line.split()[0] for line in data.splitlines() if line.endswith(b' blob')}

    missing = expected - objects()
    if missing:
        print(f'Importing {len(missing)} missing Git blobs from the verified local snapshot', flush=True)
        with subprocess.Popen([*git, 'fast-import', '--quiet', '--max-pack-size=512m'], stdin=subprocess.PIPE, env=env) as proc:
            for idx, (name, mode, digest) in enumerate(files, start=1):
                if digest not in missing:
                    continue
                path = SRC / os.fsdecode(name)
                st = path.lstat()
                if mode == b'120000' and stat.S_ISLNK(st.st_mode):
                    data = os.fsencode(os.readlink(path))
                elif mode != b'120000' and stat.S_ISREG(st.st_mode):
                    data = path.read_bytes()
                else:
                    raise RuntimeError(f'Unexpected file in the verified tree: {path}')
                size = len(data)
                header = b'blob ' + str(size).encode() + b'\0'
                if hashlib.sha1(header + data, usedforsecurity=False).hexdigest().encode() != digest:
                    raise RuntimeError(f'Local blob differs from pinned tree: {path}')
                proc.stdin.write(b'blob\ndata ' + str(size).encode() + b'\n')
                proc.stdin.write(data)
                proc.stdin.write(b'\n')
                missing.remove(digest)
                if idx % 100000 == 0:
                    print(f'Imported source objects through path {idx}', flush=True)
            proc.stdin.write(b'done\n')
            proc.stdin.close()
            if proc.wait():
                raise SystemExit('Git pack import failed')
        if expected - objects():
            raise SystemExit('Local Git blobs remain missing')
    subprocess.run([*git, 'read-tree', PIN], check=True, env=env)
    subprocess.run([*git, 'update-index', '--ignore-submodules', '--refresh'], check=True, env=env)
    subprocess.run([*git, 'diff', '--quiet', '--ignore-submodules=all', 'HEAD', '--'], check=True, env=env)
    with (BASE / 'CHROMIUM-GIT-VERIFIED').open('x') as log:
        log.write(PIN + '\n')
    print('Complete pinned Chromium source materialized as local Git objects', flush=True)


if __name__ == '__main__':
    main()
