import hashlib
import json
import os
import re
import resource
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from xml.sax.saxutils import escape

from elftools.elf.elffile import ELFFile


PORT = Path('/home/yeisu/chromaos-port')
BUILD = PORT / 'platform2-build-r150'
DIST = PORT / 'xiaomi-elish-linux/dist'
SOURCE = DIST / 'firmware-candidate-01/rootfs.img'
DEST = DIST / 'firmware-candidate-03-r150'
STAGE = BUILD / 'gobject-ffi6-r150.e9HjPZCf/stage'
SMOKE = BUILD / 'smoke-r150._sgjdk5k'
SOURCE_SHA = 'ebc506efdc13dd3ccb190010cf566a17001706c7ba01df5c5e7644efe824f559'
SIZE = 2351955968
LIBS = {
    'libbase-core.so': ('libbase-core.so', '515c1a26778583f4d14a7a8e3ad507192a01eba6f9c5314b089d3144f1cf8ac4'),
    'libcairo.so.2': ('libcairo.so.2.11804.4', 'b737a01a1c31ef4487a0ae1bf0279d51c79ca2ee0a42c2838960543addb8e6aa'),
    'libfontconfig.so.1': ('libfontconfig.so.1.13.0', 'f77412b571321d73cf46063c03f99586af1f76be314a6fc15ce19f1a9c7b1e23'),
    'libgobject-2.0.so.0': ('libgobject-2.0.so.0.7600.4', 'cfb7574e7913c851df13d840f88712b0f51af284f6a63e16e9b97171de88e52c'),
    'libharfbuzz.so.0': ('libharfbuzz.so.0.60850.0', '3622e11f26539ce4d403fae25dd48dcef291b88e3e1e859cf32f8826d1fe2785'),
    'libre2.so.11': ('libre2.so.11.0.0', '15e4075a29ceee3736fe7bbe6150dec9c5929fa847305ccdd339d77be8b0ab7b'),
}
BAD_LOADER = re.compile(r'undefined symbol|symbol lookup error|not found|cannot open|cannot load|wrong ELF|illegal instruction', re.I)
MAPPING = re.compile(r'^\s*(\S+)\s*=>\s*(/[^\n]+?)\s+\(0x[\da-fA-F]+\)', re.M)
FLAGGED = re.compile(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|ldapr|xpaci|xpacd)\w*\b', re.M)


def require(condition, error):
    if not condition:
        raise RuntimeError(error)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def command(*args, log=None, timeout=120, env=None, cwd=None, input_text=None):
    argv = list(map(str, args))
    proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors='replace', timeout=timeout, env=env,
                          cwd=cwd, input=input_text)
    if log is not None:
        log.write_text(proc.stdout, encoding='utf-8')
    require(proc.returncode == 0, f'{argv[0]} failed ({proc.returncode}): {proc.stdout[-2800:]}')
    return proc.stdout


def geometry(image):
    out = command('dumpe2fs', '-h', image)
    data = dict(line.split(':', 1) for line in out.splitlines() if ':' in line)
    keys = ('Filesystem volume name', 'Filesystem UUID', 'Block count', 'Block size',
            'Reserved block count', 'Filesystem features')
    require(data['Filesystem state'].strip() == 'clean', 'Filesystem is not clean')
    return {key: data[key].strip() for key in keys}


@contextmanager
def mounted(image, root, readonly):
    require(image.resolve(strict=True) == image and stat.S_ISREG(image.lstat().st_mode), image)
    require(root.resolve(strict=True) == root and root.is_dir() and not os.path.ismount(root), root)
    require(image.parent == root.parent and image.parent.parent == DIST
            and image.parent.name.startswith('.firmware-candidate-03-r150.')
            and image.name == 'rootfs.img' and image.stat().st_nlink == 1
            and not image.samefile(SOURCE), f'Not an independent candidate image: {image}')
    options = 'loop,ro,noload,nosuid,nodev' if readonly else 'loop,rw,nosuid,nodev,noexec'
    command('sudo', '-n', 'mount', '-t', 'ext4', '-o', options, image, root, timeout=40)
    restore = None
    try:
        dev, fstype = command('findmnt', '-n', '-o', 'SOURCE,FSTYPE', '--mountpoint', root).split()
        require(fstype == 'ext4' and re.fullmatch(r'/dev/loop\d+', dev), (dev, fstype))
        backing = command('sudo', '-n', 'losetup', '--noheadings', '--output', 'BACK-FILE', dev).strip()
        require(Path(backing).resolve(strict=True) == image, (backing, image))
        require(bool(os.statvfs(root).f_flag & os.ST_RDONLY) == readonly, 'Wrong mount access mode')
        if not readonly:
            reserve = Path('/sys/fs/ext4') / Path(dev).name / 'reserved_clusters'
            initial = reserve.read_text(encoding='ascii').strip()
            require(re.fullmatch(r'\d+', initial), f'Unexpected reserved cluster value: {initial}')
            restore = (reserve, initial)
            command('sudo', '-n', 'tee', '--', reserve, input_text='0\n', timeout=10)
            require(reserve.read_text(encoding='ascii').strip() == '0', f'Unable to set temporary reserve: {reserve}')
            print(f'{dev}: mount-local reserved clusters {initial} -> 0', flush=True)
        yield
    finally:
        try:
            if restore is not None:
                reserve, initial = restore
                command('sudo', '-n', 'tee', '--', reserve, input_text=initial + '\n', timeout=10)
        finally:
            command('sudo', '-n', 'umount', '--', root, timeout=40)


def lib_info(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        require(elf.elfclass == 64 and elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN', path)
        tags = tuple(elf.get_section_by_name('.dynamic').iter_tags())
    return ({tag.soname for tag in tags if tag.entry.d_tag == 'DT_SONAME'},
            {tag.needed for tag in tags if tag.entry.d_tag == 'DT_NEEDED'},
            {tag.entry.d_tag for tag in tags if tag.entry.d_tag in ('DT_RPATH', 'DT_RUNPATH')})


def lib_at(root, name, disk_name):
    directory = root / 'usr/lib64'
    target = directory / disk_name
    require(target.resolve(strict=True) == target and stat.S_ISREG(target.lstat().st_mode), target)
    if name != disk_name:
        require((directory / name).readlink() == Path(disk_name), f'Unexpected SONAME link: {name}')
    return target


def metadata(path):
    st = path.stat()
    attrs = {name: os.getxattr(path, name) for name in os.listxattr(path)}
    require(st.st_uid == st.st_gid == 0 and stat.S_IMODE(st.st_mode) == 0o755 and st.st_nlink == 1, path)
    require(not {'security.ima', 'security.evm', 'security.capability'} & attrs.keys(), f'Protected metadata on {path}')
    return st.st_ino, st.st_uid, st.st_gid, st.st_mode, st.st_nlink, attrs


def verify_guest(root, reports):
    home = reports / 'home'
    home.mkdir()
    cache = home / 'font-cache'
    cache.mkdir()
    config = home / 'fonts.conf'
    config.write_text('<?xml version="1.0"?><fontconfig>'
                      f'<dir>{escape(str(root / "usr/share/fonts"))}</dir>'
                      f'<cachedir>{escape(str(cache))}</cachedir></fontconfig>\n', encoding='utf-8')
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(home), 'XDG_CACHE_HOME': str(cache),
           'FONTCONFIG_FILE': str(config), 'LC_ALL': 'C.UTF-8'}
    paths = ':'.join(str(root / rel) for rel in ('lib64', 'usr/lib64', 'lib', 'usr/lib'))
    prefix = ['qemu-aarch64', '-cpu', 'cortex-a76', '-L', root, '-E', 'LD_BIND_NOW=yes']
    loader = [root / 'lib64/ld-linux-aarch64.so.1', '--inhibit-cache', '--library-path', paths]
    require(loader[0].resolve(strict=True).is_relative_to(root), 'Loader outside mounted rootfs')

    def trace(path, must_load):
        log = reports / f'{path.name}.loader.log'
        out = command(*prefix, '-E', 'LD_TRACE_LOADED_OBJECTS=1', '-E', 'LD_WARN=yes', *loader,
                      path, log=log, env=env, cwd=home, timeout=20)
        require(not BAD_LOADER.search(out), f'Loader diagnostic: {log}')
        mapped = {name: Path(value).resolve(strict=True) for name, value in MAPPING.findall(out)}
        require(mapped and all(p.is_relative_to(root) for p in mapped.values()), f'External or missing libraries: {log}')
        require('libffi.so.7' not in mapped and set(must_load) <= mapped.keys(), f'Unexpected runtime set: {log}')
        for name in mapped.keys() & LIBS.keys():
            require(mapped[name] == root / 'usr/lib64' / LIBS[name][0], f'Wrong library for {name}: {log}')
        return sorted(mapped.keys() & LIBS.keys())

    runtimes = {
        'sbin/cros_sysrq_init': ('libbase-core.so',),
        'sbin/chromeos_startup': ('libbase-core.so', 'libre2.so.11'),
        'sbin/crash_reporter': ('libbase-core.so', 'libre2.so.11'),
        'sbin/session_manager': ('libbase-core.so', 'libre2.so.11'),
        'usr/bin/backlight_tool': ('libbase-core.so',),
        'usr/bin/bootsplash': ('libbase-core.so', 'libre2.so.11'),
        'usr/bin/process_killer': ('libbase-core.so', 'libre2.so.11'),
        'usr/bin/pango-view': ('libcairo.so.2', 'libfontconfig.so.1', 'libgobject-2.0.so.0', 'libharfbuzz.so.0', 'libffi.so.6'),
        'opt/google/chrome/chrome': ('libfontconfig.so.1', 'libffi.so.6'),
        'usr/bin/shill': ('libbase-core.so', 'libre2.so.11'),
        'usr/bin/anomaly_detector': ('libbase-core.so', 'libre2.so.11'),
        'usr/sbin/debugd': ('libbase-core.so', 'libre2.so.11'),
    }
    tested = {rel: trace(root / rel, expected) for rel, expected in runtimes.items()}
    probe = SMOKE / 're2-gobject-smoke'
    trace(probe, ('libre2.so.11', 'libgobject-2.0.so.0', 'libffi.so.6'))
    for case, expected in {'re2': 'captured 870', 'gobject': 'returned 42'}.items():
        out = command(*prefix, *loader, probe, case, log=reports / f'{case}.log', env=env, cwd=home, timeout=20)
        require(expected in out, f'Unexpected {case} result: {out}')

    base_probe = reports / 'libbase-smoke'
    source = '\n'.join([
        '#include <dlfcn.h>',
        '#include <stddef.h>',
        '#include <stdio.h>',
        '#include <unistd.h>',
        'int main(void) {',
        '    void *handle = dlopen("libbase-core.so", RTLD_NOW | RTLD_LOCAL);',
        '    if (!handle) { fprintf(stderr, "%s\\n", dlerror()); return 1; }',
        '    size_t (*get_page_size)(void) = dlsym(handle, "_ZN4base11GetPageSizeEv");',
        '    if (!get_page_size) { fprintf(stderr, "%s\\n", dlerror()); return 2; }',
        '    size_t page = get_page_size();',
        '    if (!page || page != (size_t)sysconf(_SC_PAGESIZE)) return 3;',
        '    printf("libbase page size agrees with libc: %zu\\n", page);',
        '    return 0;',
        '}',
    ])
    command('clang', '--target=aarch64-linux-gnu', '-march=armv8.2-a', '-O2', '-fuse-ld=lld',
            '-Wl,-z,now', '-x', 'c', '-', '-o', base_probe, '-ldl', input_text=source,
            log=reports / 'libbase-compile.log', timeout=30)
    out = command(*prefix, *loader, base_probe, log=reports / 'libbase-runtime.log', env=env, cwd=home, timeout=20)
    require('libbase page size agrees with libc:' in out, 'libbase runtime check did not finish')

    image = reports / 'pango.png'
    command(*prefix, *loader, root / 'usr/bin/pango-view', '--backend=cairo', '--no-display',
            '--font=Noto Sans 18', '--text=Elish R150', f'--output={image}', log=reports / 'pango.log',
            env=env, cwd=home, timeout=65)
    require(image.read_bytes() == (SMOKE / 'original-pango-max.png').read_bytes(), 'Pango pixels differ from reference')
    return tested, sha(image)


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.environ['LC_ALL'] = 'C'
    require(DIST.resolve(strict=True) == DIST and SOURCE.resolve(strict=True) == SOURCE, 'Unexpected paths')
    require(not DEST.exists() and not DEST.is_symlink(), f'Will not overwrite {DEST}')
    require(SOURCE.stat().st_size == SIZE and sha(SOURCE) == SOURCE_SHA, 'Candidate-01 source hash mismatch')
    fs_before = geometry(SOURCE)
    command('sudo', '-n', 'true', timeout=10)

    smoke = json.loads((SMOKE / 'results.json').read_text(encoding='utf-8'))
    required = ('candidate-map-process_killer', 'candidate-re2', 'candidate-gobject', 'candidate-pango')
    require(all(smoke.get(key, {}).get('ok') for key in required)
            and smoke['candidate-pango'].get('max_control_identical'), 'Stage runtime baseline did not pass')
    dependencies = {}
    for name, (_, expected) in LIBS.items():
        path = STAGE / name
        require(path.resolve(strict=True) == path and sha(path) == expected, f'Staged hash mismatch: {name}')
        sonames, needed, runpaths = lib_info(path)
        require(sonames == {name} and not runpaths and 'libffi.so.7' not in needed, (name, sonames, needed, runpaths))
        require(not FLAGGED.search(command('llvm-objdump', '-d', '--no-show-raw-insn', path)), f'Flagged ISA in {name}')
        dependencies[name] = sorted(needed)
    require('libffi.so.6' in dependencies['libgobject-2.0.so.0'], 'Unexpected GObject FFI ABI')

    work = Path(tempfile.mkdtemp(prefix='.firmware-candidate-03-r150.', dir=DIST))
    root = work / 'verify-root'
    root.mkdir()
    reports = work / 'validation'
    reports.mkdir()
    raw = work / 'rootfs.img'
    sparse = work / 'rootfs.sparse.img'
    print(f'Assembling copy: {work}', flush=True)
    command('cp', '--reflink=auto', '--sparse=always', '--', SOURCE, raw)
    require(not raw.samefile(SOURCE) and raw.stat().st_nlink == 1 and sha(raw) == SOURCE_SHA, 'Copy mismatch or hardlink')

    changes = []
    with mounted(raw, root, readonly=False):
        vfs = os.statvfs(root)
        free_before = vfs.f_bfree * vfs.f_frsize
        entries = {name: lib_at(root, name, disk_name) for name, (disk_name, _) in LIBS.items()}
        growth = sum(max((STAGE / name).stat().st_size - path.stat().st_size, 0) for name, path in entries.items())
        require(free_before > growth + 2 * 1024 * 1024, f'Insufficient free blocks: {free_before} vs growth {growth}')
        before = {name: metadata(path) for name, path in entries.items()}
        for name, target in entries.items():
            require(lib_info(target)[0] == {name}, f'Original library SONAME mismatch: {target}')
            original = sha(target)
            source = STAGE / name
            command('sudo', '-n', 'dd', f'if={source}', f'of={target}', 'bs=1M', 'conv=notrunc,fsync', 'status=none', timeout=30)
            if target.stat().st_size != source.stat().st_size:
                require(lib_at(root, name, LIBS[name][0]) == target and metadata(target) == before[name], target)
                command('sudo', '-n', 'truncate', '--size', source.stat().st_size, '--', target, timeout=10)
            require(sha(target) == LIBS[name][1] and metadata(target) == before[name], f'Write verification failed: {target}')
            changes.append({'path': '/' + str(target.relative_to(root)), 'soname': name,
                            'original_sha256': original, 'new_sha256': LIBS[name][1], 'needed': dependencies[name]})
            print(f'  verified {name}, inode and metadata retained', flush=True)
        vfs = os.statvfs(root)
        free_after = vfs.f_bfree * vfs.f_frsize

    require(raw.stat().st_size == SIZE and geometry(raw) == fs_before, 'Rootfs geometry changed')
    fsck = command('e2fsck', '-fn', raw, log=reports / 'e2fsck.log', timeout=90)
    print(fsck.strip().splitlines()[-1], flush=True)
    with mounted(raw, root, readonly=True):
        require((root / 'lib/modules/7.3.0-elish-arm64+').is_dir(), 'Expected elish kernel modules absent')
        for name, (disk_name, expected) in LIBS.items():
            require(sha(lib_at(root, name, disk_name)) == expected, f'Readback mismatch: {disk_name}')
        tested, render_sha = verify_guest(root, reports)
    require(not os.path.ismount(root) and root.resolve(strict=True) == work / 'verify-root', 'Unexpected mount directory')
    root.rmdir()
    print(f'{len(tested)} rootfs loader probes and 4 runtime smoke checks passed', flush=True)

    command('img2simg', raw, sparse, '4096')
    expanded = work / 'verify-expanded.img'
    command('simg2img', sparse, expanded)
    require(expanded.resolve(strict=True) == work / 'verify-expanded.img' and not expanded.samefile(raw)
            and expanded.stat().st_nlink == 1 and expanded.stat().st_size == SIZE, 'Unexpected expanded image path or size')
    command('cmp', '-s', '--', raw, expanded)
    expanded.unlink()
    require(sha(SOURCE) == SOURCE_SHA, 'Candidate-01 source changed')
    report = {'source': str(SOURCE), 'source_sha256': SOURCE_SHA, 'raw_sha256': sha(raw),
              'sparse_sha256': sha(sparse), 'image_bytes': SIZE, 'sparse_bytes': sparse.stat().st_size,
              'files': changes, 'filesystem': fs_before, 'free_before_bytes': free_before,
              'free_after_bytes': free_after, 'e2fsck': 'pass', 'sparse_roundtrip': 'byte-identical',
              'cpu': 'qemu-aarch64 cortex-a76', 'loader_probes': tested, 'pango_sha256': render_sha,
              'runtime_probes': ['libbase page size', 'RE2 capture', 'GObject signal via libffi.so.6',
                                 'Pango PNG byte-identical to original max-CPU reference'],
              'hardware_tested': False}
    (work / 'MANIFEST.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    (work / 'SHA256SUMS').write_text(f"{report['raw_sha256']}  rootfs.img\n{report['sparse_sha256']}  rootfs.sparse.img\n", encoding='utf-8')
    for log in reports.glob('*.loader.log'):
        out = log.read_text(encoding='utf-8')
        log.write_text(out.replace(str(work), str(DEST)), encoding='utf-8')
    require(work.resolve(strict=True) == work and work.parent == DIST
            and work.name.startswith('.firmware-candidate-03-r150.'), f'Unexpected work directory: {work}')
    require(DEST.parent.resolve(strict=True) == DIST and not DEST.exists() and not DEST.is_symlink(), DEST)
    command('mv', '-nT', '--', work, DEST)
    require(not work.exists() and (DEST / 'MANIFEST.json').is_file(), 'Candidate promotion failed')
    print(f'Candidate: {DEST}', flush=True)
    print(f"raw_sha256={report['raw_sha256']}\nsparse_sha256={report['sparse_sha256']}\nfree_after_bytes={free_after}", flush=True)


if __name__ == '__main__':
    main()
