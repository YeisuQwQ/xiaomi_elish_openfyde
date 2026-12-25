import argparse
import hashlib
import os
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath


VOLUME = Path('/mnt/elish-r150-build')
BASE = VOLUME / 'r150'
PIN = 'ecc01deb9f16701663d9e1874aeca96216406b5b'
SRC = BASE / 'chrome/src'
MAX_BYTES = 42 * 1024**3


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def git(*args, input_data=None, timeout=60):
    return subprocess.run(['git', '-C', str(SRC), *args], input=input_data, stdout=subprocess.PIPE,
                          check=True, timeout=timeout,
                          env={**os.environ, 'GIT_NO_LAZY_FETCH': '1', 'GIT_TERMINAL_PROMPT': '0'}).stdout


def source_map():
    entries = {}
    for line in git('ls-tree', '-r', '-z', PIN).split(b'\x00'):
        if not line:
            continue
        fields, name = line.split(b'\t', 1)
        mode, kind, sha = fields.decode('ascii').split()
        relative = name.decode('utf-8', 'surrogateescape')
        if kind == 'blob':
            entries[relative] = (mode, sha)
    return entries


def blob_id(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data, usedforsecurity=False).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--working-tree', type=Path)
    parser.add_argument('--gitiles', action='store_true')
    args = parser.parse_args()
    require(git('rev-parse', 'HEAD').decode().strip() == PIN, 'Wrong base Chromium commit')
    entries = source_map()
    if args.working_tree:
        root = args.working_tree.resolve(strict=True)
        require(root.parent.parent == BASE and root.parent.name.startswith('chromium-snapshot.') and root.name == 'src',
                'Unexpected Chromium snapshot worktree')
    else:
        import tempfile

        root = Path(tempfile.mkdtemp(prefix='chromium-snapshot.', dir=BASE)) / 'src'
        root.mkdir()
    print(f'Source snapshot destination: {root}', flush=True)
    total = count = 0
    seen = set()
    delayed_links = []
    prefix = f'chromium-{PIN}'
    with tarfile.open(fileobj=sys.stdin.buffer, mode='r|gz') as archive:
        for member in archive:
            bits = PurePosixPath(member.name).parts
            require((not bits and member.isdir()) or (bits and bits[0] != '/' and '..' not in bits and '.' not in bits),
                    f'Unexpected archive path: {member.name}')
            if not args.gitiles:
                require(bits and bits[0] == prefix, f'Unexpected mirror archive prefix: {member.name}')
                bits = bits[1:]
            if not bits or member.isdir():
                continue
            require('.git' not in bits and not any('\\' in part for part in bits), member.name)
            rel = '/'.join(bits)
            require(rel in entries and rel not in seen, f'Untracked or duplicate source path: {rel}')
            mode, sha = entries[rel]
            seen.add(rel)
            outfile = root.joinpath(*bits)
            require(outfile.parent.resolve().is_relative_to(root), rel)
            outfile.parent.mkdir(parents=True, exist_ok=True)
            if member.issym():
                require(mode == '120000', rel)
                data = os.fsencode(member.linkname)
                require(blob_id(data) == sha, f'Link identity mismatch: {rel}')
                require(not os.path.isabs(member.linkname) and (outfile.parent / member.linkname).resolve().is_relative_to(root),
                        f'Link escapes snapshot: {rel}')
                delayed_links.append((outfile, member.linkname))
            elif member.isfile():
                require(mode in ('100644', '100755'), rel)
                total += member.size
                require(total <= MAX_BYTES and member.size <= 256 * 1024**2, 'Source content exceeds configured budget')
                stream = archive.extractfile(member)
                require(stream is not None, member.name)
                digest = hashlib.sha1(b'blob ' + str(member.size).encode() + b'\0', usedforsecurity=False)
                with outfile.open('xb') as out:
                    for data in iter(lambda: stream.read(1024**2), b''):
                        digest.update(data)
                        out.write(data)
                require(digest.hexdigest() == sha, f'Source blob identity mismatch: {rel}')
                outfile.chmod(0o755 if mode == '100755' else 0o644)
            else:
                raise RuntimeError(f'Unsupported archive member: {rel}')
            count += 1
            if count % 20000 == 0:
                print(f'Verified {count} blobs, {total / 1024**3:.1f} GiB', flush=True)
    require(seen == entries.keys(), f'Snapshot incomplete: {len(entries.keys() - seen)} missing tracked files')
    for outfile, value in delayed_links:
        outfile.symlink_to(value)
    require((root / 'ash/BUILD.gn').is_file() and (root / 'chrome/BUILD.gn').is_file(), 'Ash/Chrome missing')
    (root.parent / 'PINNED-SOURCE-TREE').write_text(f'{PIN}\nfiles={count}\nbytes={total}\n', encoding='ascii')
    print(f'Verified Chromium snapshot, {count} pinned files: {root}', flush=True)


if __name__ == '__main__':
    main()
