import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, '/mnt/e/AI2/tmp')
import elish04_build as b
import elish04_clean_build as cb

WORK = cb.WORK
TREE = b.LAB/'c04-build.ips_8n65/tree'
INC = b.LAB.parent/'native-d-build/sdk/extracted/sysroot/usr/include'


def build_check(dst):
    b.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-march=armv8.2-a+norcpc', '-Wall', '-Wextra', '-Werror',
           '-I', INC/'libdrm', b.TOOLS/'elish04_slim_init.c', '-o', dst],
          log=dst.parent/'compile-init.log')
    b.require(not b.elf_deps(dst), 'slim init not static')
    b.run(['aarch64-linux-gnu-gcc', '-O2', '-march=armv8.2-a+norcpc', '-fstack-protector-strong',
           '-D_FORTIFY_SOURCE=2', '-Wl,-z,relro,-z,now', '-idirafter', str(INC),
           '/mnt/e/AI2/tmp/elish04_check.c',
           '-Wl,-rpath-link,'+str(TREE/'usr/lib64'), '-Wl,-rpath-link,'+str(TREE/'lib64'),
           str(TREE/'usr/lib64/libgbm.so.1'), str(TREE/'usr/lib64/libEGL.so.1'), '-ldl',
           '-o', str(dst.parent/'probe')],
          log=dst.parent/'compile-check.log')
    b.require(b.elf_deps(dst.parent/'probe'), 'dynamic GPU checker has no dependencies')


class CpioBuilder:
    def __init__(self):
        self.data = bytearray()
        self.ino = 0
        self.seen = set()

    def emit(self, name, mode, payload=b'', rdev=(0, 0), link=None):
        if name != 'TRAILER!!!' and name in self.seen:
            return
        self.seen.add(name)
        self.ino += 1
        if link is not None:
            payload = link.encode()
            mode = 0o120777
            rdev = (0, 0)
        rn = name.encode() + b'\0'
        words = (self.ino, mode, 0, 0, 2 if mode & 0o170000 == 0o040000 else 1, 0,
                 len(payload), 0, 0, rdev[0], rdev[1], len(rn), 0)
        hdr = ('070701' + ''.join(f'{w:08x}' for w in words)).encode('ascii') + rn
        self.data.extend(hdr + bytes((-len(hdr)) % 4) + payload + bytes((-len(payload)) % 4))

    def parents(self, name):
        cur = ''
        for part in name.split('/')[:-1]:
            cur = (cur + '/' + part).lstrip('/')
            if cur not in self.seen:
                self.emit(cur, 0o40755)

    def add_file(self, name, src):
        if name in self.seen:
            return
        self.parents(name)
        if src.is_symlink():
            self.emit(name, 0o120777, link=os.readlink(src))
        else:
            self.emit(name, 0o100000 | (src.stat().st_mode & 0o7777), src.read_bytes())

    def add_dir(self, name):
        if name not in self.seen:
            self.parents(name)
            self.emit(name, 0o40755)

    def finish(self, path):
        self.emit('TRAILER!!!', 0)
        raw = bytes(self.data + bytes(-len(self.data) % 512))
        path.write_bytes(raw)
        return len(raw)


def needed_closure(extra):
    def needed(path):
        r = subprocess.run(['aarch64-linux-gnu-readelf', '-d', str(path)], capture_output=True, text=True)
        return [l.split('[')[1].split(']')[0] for l in r.stdout.splitlines() if '(NEEDED)' in l]

    allfiles = set()
    queue = []
    for rel in extra:
        p = TREE/rel
        if p.exists() and not allfiles.__contains__(rel):
            allfiles.add(rel)
            if p.is_symlink():
                target = (TREE / os.path.normpath(str(p.parent.relative_to(TREE)) + '/' + os.readlink(p)))
                tr = str(target.relative_to(TREE))
                if (TREE/tr).is_file() and not (TREE/tr).is_symlink() and tr not in allfiles:
                    allfiles.add(tr)
                    queue.append(TREE/tr)
            elif p.is_file():
                queue.append(p)
    while queue:
        f = queue.pop()
        for soname in needed(f):
            for loc in ('usr/lib64', 'lib64'):
                p = TREE/loc/soname
                if p.is_symlink():
                    rel = str(p.relative_to(TREE))
                    if rel not in allfiles:
                        allfiles.add(rel)
                    target = (TREE / os.path.normpath(str(p.parent.relative_to(TREE)) + '/' + os.readlink(p)))
                    tr = str(target.relative_to(TREE))
                    if tr not in allfiles and (TREE/tr).exists():
                        allfiles.add(tr)
                        if (TREE/tr).is_file() and not (TREE/tr).is_symlink():
                            queue.append(TREE/tr)
                elif p.is_file():
                    rel = str(p.relative_to(TREE))
                    if rel not in allfiles:
                        allfiles.add(rel)
                        queue.append(p)
                else:
                    r = subprocess.run(['bash', '-c', f'cd {TREE} && find -L lib64 usr/lib64 -maxdepth 3 -type f -name {soname} -print -quit'], capture_output=True, text=True)
                    if r.stdout.strip():
                        rr = r.stdout.strip().lstrip('./')
                        if rr not in allfiles:
                            allfiles.add(rr)
                            queue.append(TREE/rr)
    return sorted(allfiles)


def main():
    out = Path(sys.argv[1]).resolve(strict=True)
    check = out/'check'
    build_check(check)
    extra = ['usr/lib64/libminigbm.so.1.0.0', 'usr/lib64/libdrm.so.2.124.0',
             'usr/lib64/libEGL.so.1.0.0', 'usr/lib64/libGLESv2.so.2.0.0',
             'usr/lib64/libgallium-26.1.8.so', 'usr/lib64/libgbm.so.1', 'usr/lib64/libEGL.so.1',
             'lib64/ld-linux-aarch64.so.1', 'lib64/libc.so.6', 'lib64/libm.so.6',
             'lib/firmware/qcom/a650_sqe.fw', 'lib/firmware/qcom/a650_gmu.bin',
             'lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn',
             'lib/firmware/novatek/nt36523-csot.bin']
    allfiles = needed_closure(extra)
    c = CpioBuilder()
    for name in ('dev', 'proc', 'sys', 'tmp', 'run', 'sbin', 'lib', 'lib64', 'usr', 'usr/lib64'):
        c.add_dir(name)
    c.emit('dev/console', 0o20600, rdev=(5, 1))
    c.emit('dev/kmsg', 0o20600, rdev=(1, 11))
    c.emit('dev/null', 0o20666, rdev=(1, 3))
    c.emit('dev/zero', 0o20666, rdev=(1, 5))
    c.emit('sbin/check', 0o100755, check.read_bytes())
    c.emit('sbin/probe', 0o100755, (out/'probe').read_bytes())
    c.emit('init', 0o120777, link='sbin/check')
    c.emit('lib/ld-linux-aarch64.so.1', 0o120777, link='../lib64/ld-linux-aarch64.so.1')
    for f in allfiles:
        c.add_file(f, TREE/f)
    cpio = out/'slim.cpio'
    size = c.finish(cpio)
    raw = cpio.read_bytes()
    trailer = raw.rfind(b'TRAILER!!!')
    print('files', len(allfiles), 'cpio', size, flush=True)
    gz = out/'slim.cpio.gz'
    gz.write_bytes(gzip.compress(raw, compresslevel=3, mtime=0))
    print('gzip', gz.stat().st_size, flush=True)
    (out/'slim-files.json').write_text(json.dumps(allfiles, indent=1) + '\n')


if __name__ == '__main__':
    main()
