import argparse
import concurrent.futures
import gzip
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path


PORT = Path('/home/yeisu/chromaos-port')
PROJECT = PORT / 'xiaomi-elish-linux'
LAB = PORT / 'platform2-build-r150/stateful-lab'
SOURCE = PROJECT / 'dist/firmware-candidate-03-r150/rootfs.img'
KERNEL = PROJECT / 'build/kernel-out/esp/Image'
SOURCE_DIGEST = '50c5fa4c5db391c9acbcc3aa926331bbc29b252efd0bdef719b60304718063c3'
ROOT_START = 8390656
STATE_START = 2048
STATE_BYTES = 4 * 1024**3
DISK_BYTES = 7 * 1024**3
SECTOR = 512
NAMES = ('layout-switch', 'layout-state')
TIMEOUT = 165
ROOTDEV_PATH = '/usr/lib64/librootdev.so.1.0'
GLIB_FILES = tuple(f'lib{name}-2.0.so.0.7600.4' for name in ('glib', 'gobject', 'gmodule', 'gthread', 'gio'))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def digest(path, offset=0, count=None):
    with path.open('rb') as stream:
        stream.seek(offset)
        result = hashlib.sha256()
        while count is None or count > 0:
            data = stream.read(8 * 1024**2 if count is None else min(count, 8 * 1024**2))
            if not data:
                require(count is None, f'Truncated input: {path}')
                break
            result.update(data)
            if count is not None:
                count -= len(data)
    return result.hexdigest()


def run(args, log=None, timeout=120):
    argv = list(map(str, args))
    proc = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          timeout=timeout, text=True, errors='replace', env={**os.environ, 'LC_ALL': 'C'})
    if log:
        log.write_text(proc.stdout, encoding='utf-8')
    require(proc.returncode == 0, f'{argv[0]} failed ({proc.returncode}): {proc.stdout[-2600:]}')
    return proc.stdout


def file_check(path):
    require(path.resolve(strict=True) == path and stat.S_ISREG(path.lstat().st_mode), path)


def validate_kernel(path):
    file_check(path)
    if path == KERNEL:
        return
    bundle = path.parent
    require(path.name == 'Image' and bundle.name == 'stage' and bundle.parent.parent == LAB
            and bundle.parent.name.startswith('kernel-quota.'), 'Kernel image is outside the lab')
    raw = path.read_bytes()
    start = raw.index(b'IKCFG_ST') + 8
    config = gzip.decompress(raw[start:raw.index(b'IKCFG_ED', start)]).splitlines()
    require(b'CONFIG_QUOTA=y' in config and b'CONFIG_QFMT_V2=y' in config, 'Wrong lab kernel configuration')


def module_plan(bundle):
    release_file = bundle / 'kernelrelease'
    file_check(release_file)
    release = release_file.read_text(encoding='ascii').strip()
    require(re.fullmatch(r'7\.3\.0-elish-arm64-lab(?:quota|vtpm)\+?', release), release)
    modules = bundle / 'lib/modules' / release
    require(modules.resolve(strict=True) == modules and (modules / 'modules.dep').is_file(), modules)
    root_dest = f'/lib/modules/{release}'
    commands = [f'mkdir {root_dest}']
    checks = []
    for folder, dirs, names in os.walk(modules):
        base = Path(folder)
        for name in sorted(dirs + names):
            path = base / name
            if path.is_symlink():
                require(path.parent == modules and name in ('build', 'source'), f'Unexpected module symlink: {path}')
                if name in dirs:
                    dirs.remove(name)
                continue
            rel = path.relative_to(modules)
            require(all(re.fullmatch(r'[\w.+-]+', part, re.ASCII) for part in rel.parts), path)
            dest = f'{root_dest}/{rel}'
            if path.is_dir():
                commands.append(f'mkdir {dest}')
            else:
                file_check(path)
                commands.append(f'write {path} {dest}')
                if name in ('modules.dep', 'squashfs.ko.zst', 'dm-thin-pool.ko.zst', 'tpm_vtpm_proxy.ko.zst'):
                    checks.append((dest, path))
        dirs.sort()
    require(len(checks) == (4 if 'labvtpm' in release else 3), 'Missing module readback targets')
    return commands, checks, release


def make_root(work, rootdev, bundle, openssl, glib):
    file_check(SOURCE)
    require(SOURCE.stat().st_size == 2351955968 and digest(SOURCE) == SOURCE_DIGEST, 'Unexpected candidate image')
    root = work / 'instrumented-rootfs.img'
    probe = work / 'elish-stateful-lab-probe'
    job = work / 'elish-stateful-lab.conf'
    watcher = work / 'elish-stateful-lab-watch.conf'
    override = work / 'startup.override'
    run(['aarch64-linux-gnu-gcc', '-O2', '-march=armv8.2-a', '-static', '-Wall', '-Wextra', '-Werror',
         Path(__file__).resolve().with_name('elish_stateful_lab_probe.c'), '-o', probe], work / 'probe-build.log')
    job.write_text('start on (starting startup or stopped startup or starting boot-services or started boot-services or starting ui or started ui or starting reboot)\n'
                   'task\nconsole output\nimport SHUTDOWN_REASON\nexec /sbin/elish-stateful-lab-probe\n', encoding='utf-8')
    watcher.write_text('start on started udev\nconsole output\nexec /sbin/elish-stateful-lab-probe watch\n', encoding='utf-8')
    override.write_text('console output\n', encoding='utf-8')
    run(['cp', '--reflink=auto', '--sparse=always', '--', SOURCE, root])
    file_check(root)
    require(root.stat().st_nlink == 1 and not root.samefile(SOURCE), 'Lab image aliases a real input')
    if bundle:
        run(['e2fsck', '-fp', root], work / 'root-before-resize-fsck.log')
        run(['truncate', '-s', f'+{512 * 1024**2}', '--', root])
        run(['resize2fs', root], work / 'root-resize.log')
    commands = [f'write {probe} /sbin/elish-stateful-lab-probe',
                f'write {job} /etc/init/elish-stateful-lab.conf',
                f'write {watcher} /etc/init/elish-stateful-lab-watch.conf',
                f'write {override} /etc/init/startup.override',
                'set_inode_field /sbin/elish-stateful-lab-probe mode 0100755']
    checks = [('/etc/init/elish-stateful-lab.conf', job), ('/etc/init/elish-stateful-lab-watch.conf', watcher),
              ('/etc/init/startup.override', override), ('/sbin/elish-stateful-lab-probe', probe)]
    replacements = {ROOTDEV_PATH: rootdev} if rootdev else {}
    if openssl:
        for name in ('libcrypto.so.3', 'libssl.so.3'):
            replacements[f'/usr/lib64/{name}'] = openssl / name
    if glib:
        for name in GLIB_FILES:
            replacements[f'/usr/lib64/{name}'] = glib / name
    for inside, replacement in replacements.items():
        prior = run(['debugfs', '-R', f'stat {inside}', root])
        require('Type: regular' in prior and re.search(r'\bLinks:\s+1\b', prior), prior)
        require(not re.search(r'File ACL:\s+[1-9]\d*', prior), f'Protected metadata: {inside}')
        attrs = run(['debugfs', '-R', f'ea_list {inside}', root])
        require('Extended attributes:' not in attrs, f'Unexpected metadata: {inside}')
        commands += [f'rm {inside}', f'write {replacement} {inside}',
                     f'set_inode_field {inside} mode 0100755']
        checks.append((inside, replacement))
    release = None
    if bundle:
        extra, verify, release = module_plan(bundle)
        commands += extra
        checks += verify
    script = work / 'debugfs-commands.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    run(['debugfs', '-w', '-f', script, root], work / 'instrument.log')
    for inside, expected in checks:
        extracted = work / f'{Path(inside).name}.readback'
        run(['debugfs', '-R', f'dump {inside} {extracted}', root])
        require(digest(extracted) == digest(expected), f'Instrumentation readback mismatch: {inside}')
    run(['e2fsck', '-fn', root], work / 'root-fsck.log')
    return root, digest(root), release


def make_disks(work, root, root_hash, root_part, tail_state, cases):
    state = work / 'blank-state.ext4'
    with state.open('xb') as stream:
        stream.truncate(STATE_BYTES)
    run(['mke2fs', '-q', '-F', '-t', 'ext4', '-b', '4096', '-m', '0', '-L', 'STATE',
         '-U', '51e16ca9-d5ab-4574-b0c7-1827ec021e86', '-E', 'root_owner=0:0,lazy_itable_init=0,lazy_journal_init=0', state],
        work / 'state-mkfs.log')
    run(['e2fsck', '-fn', state], work / 'state-fsck.log')
    state_hash = digest(state)
    root_sectors, remainder = divmod(root.stat().st_size, SECTOR)
    root_start = 2048 if tail_state else ROOT_START
    require(remainder == 0 and (root_start + root_sectors) * SECTOR < DISK_BYTES, 'Invalid lab disk geometry')
    metadata = {}
    for name in cases:
        directory = work / name
        directory.mkdir()
        disk = directory / 'lab-only.raw'
        with disk.open('xb') as stream:
            stream.truncate(DISK_BYTES)
        part_name = 'STATE' if name == 'layout-state' else 'switch'
        part_length = STATE_BYTES if name == 'layout-state' else 8192
        state_end = DISK_BYTES // SECTOR - 10240 if tail_state else STATE_START + part_length // SECTOR
        state_start = state_end - part_length // SECTOR
        require(root_start + root_sectors <= state_start or state_end <= root_start, 'Overlapping test partitions')
        attributes = ['--attributes=1:set:63'] if tail_state else []
        run(['sgdisk', '--clear', '--set-alignment=1', '--disk-guid=8fcb5128-4f82-40cd-ad6a-e1d9808bf803',
             f'--new=1:{state_start}:{state_end - 1}', f'--change-name=1:{part_name}',
             '--typecode=1:8300', '--partition-guid=1:901cc6fd-ac6b-48ef-844d-eae222781d69',
             f'--new={root_part}:{root_start}:{root_start + root_sectors - 1}', f'--change-name={root_part}:linux',
             f'--typecode={root_part}:8300', f'--partition-guid={root_part}:af8979fe-e11b-422c-a3bb-48bcbda0bfbc',
             *attributes, disk], directory / 'gpt-create.log')
        run(['sgdisk', '--verify', '--print', disk], directory / 'gpt.log')
        run(['dd', f'if={root}', f'of={disk}', 'bs=1M', f'seek={root_start * SECTOR // 1024**2}',
             'conv=notrunc,sparse,fsync', 'status=none'], timeout=180)
        require(digest(disk, root_start * SECTOR, root.stat().st_size) == root_hash, f'Root partition hash mismatch: {disk}')
        if name == 'layout-state':
            run(['dd', f'if={state}', f'of={disk}', 'bs=1M', f'seek={state_start * SECTOR // 1024**2}',
                 'conv=notrunc,sparse,fsync', 'status=none'], timeout=180)
            require(digest(disk, state_start * SECTOR, STATE_BYTES) == state_hash, 'STATE readback mismatch')
        metadata[name] = {'p1': part_name, 'p1_bytes': part_length, 'root_partition': root_part, 'root_sha256': root_hash,
                          'disk': str(disk), 'disk_bytes': disk.stat().st_size, 'p1_start_sector': state_start,
                          'p1_end_sector': state_end - 1, 'root_start_sector': root_start,
                          'p1_marked_expanded': tail_state}
        print(f'{name}: p1={part_name} ({part_length} bytes), p{root_part}=root verified', flush=True)
    return metadata


def boot(work, name, cpu, kernel, timeout):
    disk = work / name / 'lab-only.raw'
    file_check(disk)
    require(work.parent == LAB and work.name.startswith('ab-') and disk.stat().st_nlink == 1 and
            disk.stat().st_size == DISK_BYTES and ',' not in str(disk), 'Refusing non-lab disk')
    local = LAB / 'qemu-local'
    qemu = local / 'usr/bin/qemu-system-aarch64'
    command = [qemu, '-L', local / 'usr/share/qemu', '-machine', 'virt,gic-version=3', '-accel', 'tcg,thread=multi',
               '-cpu', cpu, '-smp', '2', '-m', '2560', '-nodefaults', '-no-user-config', '-nic', 'none',
               '-display', 'none', '-serial', 'stdio', '-monitor', 'none', '-no-reboot',
               '-device', 'ich9-ahci,id=lab-ahci', '-drive', f'file={disk},format=raw,if=none,id=lab-disk,snapshot=on',
               '-device', 'ide-hd,drive=lab-disk,bus=lab-ahci.0', '-kernel', kernel,
               '-append', 'console=ttyAMA0,115200 root=PARTLABEL=linux rw rootwait init=/sbin/init '
                          'clk_ignore_unused pd_ignore_unused loglevel=7 sysctl.kernel.print_fatal_signals=1 acpi=off']
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(work), 'TMPDIR': str(disk.parent), 'LC_ALL': 'C',
           'LD_LIBRARY_PATH': str(local / 'usr/lib/x86_64-linux-gnu')}
    log = disk.with_name(f'serial-{cpu}.log')
    logpath = disk.with_name(f'argv-{cpu}.json')
    require(not log.exists() and not log.is_symlink(), f'Existing serial log: {log}')
    with logpath.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(list(map(str, command)), indent=2) + '\n')
    edges = (digest(disk, 0, 34 * SECTOR), digest(disk, DISK_BYTES - 34 * SECTOR, 34 * SECTOR))
    print(f'Booting {name} ({cpu}); log: {log}', flush=True)
    with log.open('xb') as stream:
        try:
            result = subprocess.run(list(map(str, command)), stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=timeout, env=env, cwd=work)
            status = result.returncode
        except subprocess.TimeoutExpired:
            status = 124
    require(edges == (digest(disk, 0, 34 * SECTOR), digest(disk, DISK_BYTES - 34 * SECTOR, 34 * SECTOR)),
            f'The guest wrote the base GPT: {disk}')
    text = log.read_text(encoding='utf-8', errors='replace')
    highlights = [line for line in text.splitlines() if re.search(
        r'ELISH_LAB|PARTNAME=|sda: sda|VFS: Mounted root|Waiting for root|Kernel panic|self.repair|corrupted stateful|rootdev|'
        r'clobber|[Ff]ailed to (?:setup|mount)|[Rr]estarting system|SIGILL|do_el0_undef|invalid opcode|'
        r'error while loading|^qemu-system-aarch64:|EXT4-fs \(sda1\)', line)]
    evidence = {
        'rootfs_mounted': 'VFS: Mounted root (ext4 filesystem)' in text,
        'root_partition_probe': re.findall(r'ELISH_LAB rootdev mode=partition\s*\n(/dev/\S+)', text),
        'root_disk_probe': re.findall(r'ELISH_LAB rootdev mode=disk\s*\n(/dev/\S+)', text),
        'stateful_ext4_mount': bool(re.search(r'EXT4-fs \(sda1\): mounted filesystem', text)),
        'stateful_mount_seen': bool(re.search(r'ELISH_LAB mount .+ /mnt/stateful_partition ', text)),
        'var_home_mount_seen': 'ELISH_LAB mount-watch state=1 var=1 chronos=1' in text,
        'device_mapper_var_mount_seen': bool(re.search(r'^ELISH_LAB mount /dev/(?:mapper/\S+|dm-\d+) /var ', text, re.M)),
        'device_mapper_chronos_mount_seen': bool(re.search(r'^ELISH_LAB mount /dev/(?:mapper/\S+|dm-\d+) /home/chronos ', text, re.M)),
        'tpm_device_seen': bool(re.search(r'^ELISH_LAB mount-watch .*\btpm=1\s*$', text, re.M)),
        'tpm_unavailable': 'TPM not available' in text,
        'quota_missing': 'The kernel was not built with CONFIG_QUOTA and CONFIG_QFMT_V2' in text,
        'missing_ext4': "VFS: Can't find ext4 filesystem" in text,
        'self_repair': 'chromeos-boot-alert: self_repair' in text,
        'ui_started_event': bool(re.search(r'ELISH_LAB event=started job=ui\s*$', text, re.M)),
        'chrome_fatal_signals': sorted({int(sig) for sig in re.findall(r'chrome: chrome: potentially unexpected fatal signal (\d+)', text)}),
        'illegal_instruction_tasks': sorted(set(re.findall(r'do_el0_undef[^\n]* comm=([^ ]+)', text))),
        'restart': 'reboot: Restarting system' in text,
        'base_gpt_unchanged': True,
    }
    print(f'{name}: QEMU status={status}, serial bytes={log.stat().st_size}\n{json.dumps(evidence, ensure_ascii=False)}', flush=True)
    return {'case': name, 'cpu': cpu, 'exit': status, 'log': str(log), 'evidence': evidence, 'highlights': highlights}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--existing', type=Path)
    parser.add_argument('--case', choices=NAMES, action='append')
    parser.add_argument('--cpu', choices=('cortex-a76', 'max'), default='cortex-a76')
    parser.add_argument('--root-part', type=int, choices=(3, 36), default=36)
    parser.add_argument('--rootdev', type=Path)
    parser.add_argument('--openssl-stage', type=Path)
    parser.add_argument('--glib-stage', type=Path)
    parser.add_argument('--kernel-bundle', type=Path)
    parser.add_argument('--tail-state', action='store_true')
    parser.add_argument('--base-layout', type=Path)
    parser.add_argument('--prepared-root', type=Path)
    parser.add_argument('--timeout', type=int, default=TIMEOUT)
    args = parser.parse_args()
    require(30 <= args.timeout <= 360, 'Invalid VM timeout')
    cases = tuple(dict.fromkeys(args.case or NAMES))
    require(LAB.resolve(strict=True) == LAB, 'Unexpected lab directory')
    if args.rootdev:
        file_check(args.rootdev)
        directory = args.rootdev.parent.parent
        require(args.rootdev.name == 'librootdev.so.1.0' and args.rootdev.parent.name == 'stage' and
                directory.parent == LAB and directory.name.startswith('rootdev-fixed.'), 'Rootdev is outside the lab')
    openssl = None
    if args.openssl_stage:
        openssl = args.openssl_stage.resolve(strict=True)
        require(openssl.name == 'stage' and openssl.parent.parent == LAB and openssl.parent.name.startswith('openssl-lab.'),
                'OpenSSL stage is outside the lab')
        receipt = openssl / 'VERIFIED.sha256'
        file_check(receipt)
        checksums = {name: checksum for checksum, name in
                     (line.split() for line in receipt.read_text(encoding='ascii').splitlines())}
        for name in ('libcrypto.so.3', 'libssl.so.3'):
            path = openssl / name
            file_check(path)
            require(digest(path) == checksums.get(name), f'OpenSSL verification digest mismatch: {name}')
    glib = None
    if args.glib_stage:
        glib = args.glib_stage.resolve(strict=True)
        require(glib.name == 'stage' and glib.parent.parent == LAB.parent and glib.parent.name.startswith('glib-r150.'),
                'GLib stage is outside the lab')
        receipt = glib / 'VERIFIED.sha256'
        file_check(receipt)
        checksums = {name: checksum for checksum, name in
                     (line.split() for line in receipt.read_text(encoding='ascii').splitlines())}
        require(checksums.keys() == set(GLIB_FILES), 'Unexpected GLib receipt contents')
        for name in GLIB_FILES:
            path = glib / name
            file_check(path)
            require(digest(path) == checksums[name], f'GLib verification digest mismatch: {name}')
    if args.existing:
        require(not args.rootdev and not args.kernel_bundle and not openssl and not glib and not args.prepared_root and not args.base_layout,
                'An existing disk cannot stage new components')
        work = args.existing.resolve(strict=True)
        require(work.parent == LAB and work.name.startswith('ab-'), 'Existing disk is outside the lab')
        layout_path = work / 'disk-layouts.json'
        file_check(layout_path)
        layout = json.loads(layout_path.read_text(encoding='utf-8'))
        require(set(cases) <= layout.get('cases', layout).keys(), 'Missing recorded lab disk')
        kernel = Path(layout.get('kernel', KERNEL))
        validate_kernel(kernel)
        if 'kernel_sha256' in layout:
            require(digest(kernel) == layout['kernel_sha256'], 'Kernel has changed since the first run')
    else:
        kernel = args.kernel_bundle.resolve(strict=True) / 'Image' if args.kernel_bundle else KERNEL
        validate_kernel(kernel)
        work = Path(tempfile.mkdtemp(prefix='ab-', dir=LAB))
        print(f'Lab directory: {work}', flush=True)
        require(not args.kernel_bundle or args.tail_state, 'Expanded root requires tail-state geometry')
        if args.prepared_root:
            root = args.prepared_root.resolve(strict=True)
            file_check(root)
            require(root.name == 'instrumented-rootfs.img' and root.parent.parent == LAB
                    and root.parent.name.startswith('ab-') and args.kernel_bundle and glib and openssl and args.rootdev,
                    'Prepared root is not a verified lab image')
            expected = {ROOTDEV_PATH: args.rootdev, **{f'/usr/lib64/{name}': openssl / name for name in ('libcrypto.so.3', 'libssl.so.3')},
                        **{f'/usr/lib64/{name}': glib / name for name in GLIB_FILES}}
            for inside, source in expected.items():
                copy = work / f'{Path(inside).name}.verified'
                run(['debugfs', '-R', f'dump {inside} {copy}', root])
                require(digest(source) == digest(copy), f'Prepared root library mismatch: {inside}')
            _commands, modules, release = module_plan(args.kernel_bundle)
            for inside, source in modules:
                copy = work / f'{Path(inside).name}.verified'
                run(['debugfs', '-R', f'dump {inside} {copy}', root])
                require(digest(source) == digest(copy), f'Prepared root module mismatch: {inside}')
            run(['e2fsck', '-fn', root], work / 'root-fsck.log')
            root_hash = digest(root)
        else:
            root, root_hash, release = make_root(work, args.rootdev, args.kernel_bundle, openssl, glib)
        if args.base_layout:
            require(cases == ('layout-state',) and args.tail_state and args.root_part == 36 and args.kernel_bundle,
                    'A base layout can only supply the verified p36 STATE disk geometry')
            donor = args.base_layout.resolve(strict=True)
            require(donor.parent == LAB and donor.name.startswith('ab-'), 'Template is outside the lab')
            manifest = donor / 'disk-layouts.json'
            file_check(manifest)
            original = json.loads(manifest.read_text(encoding='utf-8'))
            layout = original['cases']['layout-state']
            original_disk = donor / 'layout-state/lab-only.raw'
            file_check(original_disk)
            require(layout['disk'] == str(original_disk) and layout['root_partition'] == 36 and
                    layout['p1'] == 'STATE' and layout['p1_start_sector'] == 6281216 and
                    layout['root_start_sector'] == 2048 and layout['disk_bytes'] == original_disk.stat().st_size == DISK_BYTES,
                    'Unexpected template disk geometry')
            directory = work / 'layout-state'
            directory.mkdir()
            disk = directory / 'lab-only.raw'
            run(['cp', '--reflink=auto', '--sparse=always', '--', original_disk, disk], timeout=320)
            file_check(disk)
            require(not disk.samefile(original_disk) and disk.stat().st_nlink == 1, 'Template clone aliases source')
            table = run(['sfdisk', '--json', disk], directory / 'gpt.json')
            partitions = json.loads(table)['partitiontable']['partitions']
            target = next(item for item in partitions if item.get('name') == 'linux')
            require(target['start'] == layout['root_start_sector'] and target['size'] * SECTOR == root.stat().st_size,
                    'Root image size does not match cloned partition')
            run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,sparse,fsync', 'status=none'], timeout=320)
            require(digest(disk, 1024**2, root.stat().st_size) == root_hash, 'Cloned root readback differs')
            metadata = {'layout-state': {**layout, 'disk': str(disk), 'root_sha256': root_hash,
                                         'template': str(original_disk)}}
            print('Copied verified GPT layout; independent root partition readback passed', flush=True)
        else:
            metadata = make_disks(work, root, root_hash, args.root_part, args.tail_state, cases)
        require(digest(SOURCE) == SOURCE_DIGEST, 'Candidate image changed')
        (work / 'disk-layouts.json').write_text(json.dumps({'cases': metadata, 'kernel': str(kernel),
                                                          'kernelrelease': release, 'kernel_sha256': digest(kernel),
                                                          'rootdev_sha256': digest(args.rootdev) if args.rootdev else None,
                                                          'openssl_sha256': {name: digest(openssl / name) for name in ('libcrypto.so.3', 'libssl.so.3')} if openssl else None,
                                                          'glib_sha256': {name: digest(glib / name) for name in GLIB_FILES} if glib else None},
                                                         indent=2) + '\n', encoding='utf-8')
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(cases)) as pool:
        results = list(pool.map(lambda case: boot(work, case, args.cpu, kernel, args.timeout), cases))
    with (work / f'boot-{args.cpu}.json').open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(results, indent=2) + '\n')
    return int(any(item['exit'] not in (0, 124) or not item['evidence']['rootfs_mounted'] for item in results))


if __name__ == '__main__':
    raise SystemExit(main())
