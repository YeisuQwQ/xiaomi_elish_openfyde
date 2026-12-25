import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
from datetime import datetime
from pathlib import Path


PORT = Path('/home/yeisu/chromaos-port')
LAB = PORT / 'platform2-build-r150/stateful-lab'
SOURCE = PORT / 'xiaomi-elish-linux/build/linux-src'
REFERENCE = LAB / 'kernel-quota.Bpb65wMY/linux-src'
PIN = b'd984cb33081aba3bdbc88404b7899bad1b863d2b'
ROOT_UUID = '5f6064ee-d6fe-43ed-8441-fba4a8476204'
DISK_SIZE = 7516192768
ROOT_SIZES = {2351955968, 2888826880}
OLD_LABS = {
    'ab-1cwuj1hf': ('instrumented-rootfs.img', 'layout-state/lab-only.raw', 'layout-switch/lab-only.raw'),
    'ab-g_kf5hzt': ('instrumented-rootfs.img',),
    'ab-jaryqllm': ('instrumented-rootfs.img', 'layout-state/lab-only.raw'),
    'ab-pucl7d5r': ('instrumented-rootfs.img', 'layout-state/lab-only.raw', 'layout-switch/lab-only.raw'),
    'ab-w7o4obst': ('instrumented-rootfs.img', 'layout-state/lab-only.raw', 'layout-switch/lab-only.raw'),
}
OLD_KERNELS = ('kernel-quota.9obTTwou', 'kernel-quota.Qe4BgsOJ')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def get(*args):
    return subprocess.check_output([str(arg) for arg in args], timeout=120)


def git(path, *args):
    return get('git', '-C', path, *args)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def regular(path):
    info = path.lstat()
    require(path.resolve(strict=True) == path and stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            f'Unexpected file, link or alias: {path}')
    return info


def paths_in_use():
    paths = set()
    for field in get('findmnt', '-J', '-l', '-o', 'TARGET').decode().splitlines():
        match = re.search(r'"target"\s*:\s*"([^"]+)"', field)
        if match:
            paths.add(match[1])
    paths.update(get('sudo', '-n', 'losetup', '-l', '-n', '-O', 'BACK-FILE').decode().splitlines())
    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal() or int(proc.name) == os.getpid():
            continue
        try:
            paths.update(os.fsdecode(arg) for arg in (proc/'cmdline').read_bytes().split(b'\0') if arg)
        except OSError:
            pass
        try:
            paths.add(os.readlink(proc/'cwd'))
            for fd in (proc/'fd').iterdir():
                try:
                    paths.add(os.readlink(fd))
                except OSError:
                    continue
        except OSError:
            pass
    return paths


def check_free(path, paths):
    absolute = str(path)
    require(not any(re.search(re.escape(absolute) + r'(?=$|[/,\s])', other) for other in paths),
            f'Path is in use: {path}')


def main():
    root_uuid = get('findmnt', '-n', '-o', 'UUID', '--mountpoint', '/').decode().strip()
    require(root_uuid == ROOT_UUID and LAB.resolve(strict=True) == LAB and LAB.stat().st_dev == Path('/').stat().st_dev,
            'The lab is not on the verified Debian disk')
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    journal = LAB / f'd-cleanup-{stamp}.jsonl'
    print('Cleanup log:', journal, flush=True)
    disk_files = []
    kernel_dirs = []
    current_patch = git(SOURCE, 'diff', '--binary', 'HEAD')
    require(git(SOURCE, 'rev-parse', 'HEAD').strip() == PIN and git(REFERENCE, 'rev-parse', 'HEAD').strip() == PIN and
            current_patch == git(REFERENCE, 'diff', '--binary', 'HEAD'), 'Kernel reference changed')
    accepted_refs = set(git(SOURCE, 'for-each-ref', '--format=%(objectname)').splitlines()) | set(
        git(REFERENCE, 'for-each-ref', '--format=%(objectname)').splitlines()) | {PIN}
    for name, files in OLD_LABS.items():
        for leaf in files:
            p = LAB / name / leaf
            if not os.path.lexists(p):
                continue
            s = regular(p)
            require(s.st_dev == LAB.stat().st_dev and (s.st_size == DISK_SIZE if p.suffix == '.raw' else s.st_size in ROOT_SIZES),
                    f'Wrong size or backing disk: {p}')
            disk_files.append((p, s.st_blocks * 512))
    for name in OLD_KERNELS:
        d = LAB / name / 'linux-src'
        if not os.path.lexists(d):
            continue
        require(d.resolve(strict=True) == d and d.is_dir() and d.stat().st_dev == LAB.stat().st_dev and
                git(d, 'rev-parse', '--absolute-git-dir').decode().strip() == str(d/'.git') and
                not (d/'.git/objects/info/alternates').exists(), f'Unexpected kernel worktree: {d}')
        require(git(d, 'rev-parse', 'HEAD').strip() == PIN and git(d, 'diff', '--binary', 'HEAD') == current_patch and
                set(git(d, 'for-each-ref', '--format=%(objectname)').splitlines()) <= accepted_refs,
                f'Unique tracked source detected: {d}')
        untracked = set(git(d, 'ls-files', '--others', '--exclude-standard', '-z').split(b'\0')) - {b''}
        require(untracked == {b'bd.sh'} and regular(d/'bd.sh') and sha(d/'bd.sh') == sha(SOURCE/'bd.sh') == sha(REFERENCE/'bd.sh'),
                f'Unique untracked source detected: {d}')
        kernel_dirs.append(d)
    usage = paths_in_use()
    for p, _ in disk_files:
        check_free(p, usage)
    for d in kernel_dirs:
        check_free(d, usage)
    before = shutil.disk_usage(LAB).free
    with journal.open('x', encoding='utf-8') as log:
        for p, allocated in disk_files:
            regular(p)
            p.unlink()
            log.write(json.dumps({'deleted': str(p), 'allocated_bytes': allocated}) + '\n')
            log.flush()
            print('Removed obsolete test image:', p, flush=True)
        for d in kernel_dirs:
            require(d.resolve(strict=True) == d and d.parent.name in OLD_KERNELS and d.parent.parent == LAB, d)
            (d.parent / f'source-{stamp}.config').write_bytes((d/'.config').read_bytes())
            (d.parent / f'source-{stamp}.patch').write_bytes(current_patch)
            allocated = int(get('du', '-sxB1', '--', d).split(maxsplit=1)[0])
            shutil.rmtree(d)
            log.write(json.dumps({'deleted': str(d), 'allocated_bytes': allocated,
                                  'stage_preserved': (d.parent/'stage').is_dir()}) + '\n')
            log.flush()
            print(f'Removed duplicate kernel worktree: {d} ({allocated/1024**3:.2f} GiB)', flush=True)
        delta = shutil.disk_usage(LAB).free - before
        log.write(json.dumps({'ext4_free_delta_bytes': delta}) + '\n')
    print(f'Debian ext4 free space increased by {delta/1024**3:.2f} GiB', flush=True)


if __name__ == '__main__':
    main()
