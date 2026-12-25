import gzip
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from elftools.elf.elffile import ELFFile

import elish_stateful_lab as lab
from probe_elish_r150_qmp_display import PREFIX, command, connect


SDK = Path('/mnt/elish-r150-build')
BUILD = SDK / 'r150'
SOURCE = BUILD / 'chrome/src'
OUT = SOURCE / 'out_arm64-generic/Release'
LLVM = SOURCE / 'third_party/llvm-build/Release+Asserts/bin'
CLANG = LLVM / 'clang'
STRIP = LLVM / 'llvm-strip'
TEMPLATE = lab.LAB / 'ab-mojo-ftstxpzz'
ROOT_IMAGE = TEMPLATE / 'instrumented-rootfs.img'
DISK_TEMPLATE = TEMPLATE / 'layout-state/lab-only.raw'
NATIVE = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build')
KERNEL_BUNDLE = NATIVE / 'kernel-display.ew1oHglz/stage'
KERNEL = KERNEL_BUNDLE / 'Image'
KERNEL_SHA = '6cf34a69bd97f19f8145b2795b72c2359a19ded54400061c4757b893f6dbf96f'
KERNEL_RELEASE = '7.3.0-elish-arm64-labdisplay'
DISK_BYTES = lab.DISK_BYTES
SCANNER = Path('/mnt/e/AI2/tmp/scan_elish_r150_rcpc.py')


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def load_segments(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        require(elf.elfclass == 64 and elf['e_machine'] == 'EM_AARCH64', f'Not AArch64 ELF: {path}')
        return [(p['p_type'], p['p_offset'], p['p_vaddr'], p['p_paddr'], p['p_filesz'], p['p_memsz'],
                 p['p_align'], p['p_flags']) for p in elf.iter_segments() if p['p_type'] == 'PT_LOAD']


def alloc_sections(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        return {section.name: (section['sh_addr'], section['sh_size'], section['sh_type'],
                               section['sh_flags'], None if section['sh_type'] == 'SHT_NOBITS' else section.data())
                for section in elf.iter_sections() if section['sh_flags'] & 2}


def debugfs_stat(root, path):
    proc = subprocess.run(['debugfs', '-R', f'stat {path}', str(root)], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors='replace', timeout=120)
    return proc.stdout


def debugfs_exists(root, path):
    return 'Inode:' in debugfs_stat(root, path)


def debugfs_ls(root, path):
    proc = subprocess.run(['debugfs', '-R', f'ls -l {path}', str(root)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, errors='replace', timeout=120)
    return proc.stdout


def stage_chrome(work):
    stage = work / 'chrome-stage'
    stage.mkdir()
    gn_args = (OUT / 'args.gn').read_text()
    env = dict(os.environ)
    env['PATH'] = f'{LLVM}:{BUILD / "depot_tools"}:' + env.get('PATH', '/usr/bin:/bin')
    env['LC_ALL'] = 'C'
    cmd = [str(SOURCE / 'third_party/chromite/bin/deploy_chrome'), '--board=arm64-generic',
           f'--build-dir={OUT}', f'--gn-args={gn_args}', '--nostrip', f'--staging-dir={stage}',
           '--staging-flags=highdpi', '--staging-only', f'--strip-bin={STRIP}', '--strip-flags=', '--verbose']
    proc = subprocess.run(cmd, cwd=SOURCE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors='replace', timeout=900)
    (work / 'deploy_chrome.log').write_text(proc.stdout)
    require(proc.returncode == 0, f'deploy_chrome failed: {proc.stdout[-4000:]}')
    icu = OUT / 'icudtl.dat'
    if icu.is_file():
        shutil.copy2(icu, stage / 'icudtl.dat')
    files = sorted(p for p in stage.rglob('*') if p.is_file())
    require(any(p.name == 'chrome' for p in files), 'No chrome binary in staging directory')
    return stage


def strip_stage(stage, work):
    records = []
    for path in sorted(p for p in stage.rglob('*') if p.is_file() and not p.is_symlink()):
        with path.open('rb') as stream:
            magic = stream.read(4)
        if magic != b'\x7fELF':
            records.append({'path': str(path.relative_to(stage)), 'elf': False, 'bytes': path.stat().st_size})
            continue
        before = alloc_sections(path)
        segments = load_segments(path)
        mode = path.stat().st_mode
        proc = subprocess.run([str(STRIP), '--strip-all-gnu', str(path)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, errors='replace', timeout=300)
        require(proc.returncode == 0, f'llvm-strip failed for {path}: {proc.stdout}')
        os.chmod(path, stat.S_IMODE(mode))
        after = alloc_sections(path)
        require(before == after, f'Strip changed allocated sections: {path}')
        require(segments == load_segments(path), f'Strip changed PT_LOAD segments: {path}')
        records.append({'path': str(path.relative_to(stage)), 'elf': True, 'bytes': path.stat().st_size,
                        'sha256': lab.digest(path), 'mode': oct(stat.S_IMODE(mode))})
    (work / 'staged-files.json').write_text(json.dumps(records, indent=2) + '\n')
    return records


def scan_rcpc(stage, work):
    targets = [OUT / 'chrome']
    for name in ('chrome_crashpad_handler', 'mojo_proxy', 'libEGL.so', 'libGLESv2.so'):
        path = stage / name
        if path.is_file():
            targets.append(path)
    proc = subprocess.run(['python3', '-B', str(SCANNER), str(CLANG), *map(str, targets)],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors='replace', timeout=900)
    (work / 'rcpc-scan.json').write_text(proc.stdout)
    (work / 'rcpc-scan.log').write_text(proc.stderr)
    require(proc.returncode == 0, f'RCpc scan failed: {proc.stderr[-3000:]}')
    data = json.loads(proc.stdout)
    for item in data['files']:
        total = sum(hit['count'] for hit in item['hits'].values())
        require(total == 0, f'RCpc instructions found in {item["path"]}: {item["hits"]}')
    return [item['path'] for item in data['files']]


def verify_kernel():
    lab.file_check(KERNEL)
    sha = hashlib.sha256(KERNEL.read_bytes()).hexdigest()
    require(sha == KERNEL_SHA, 'Display kernel digest changed')
    raw = KERNEL.read_bytes()
    start = raw.index(b'IKCFG_ST') + 8
    config = gzip.decompress(raw[start:raw.index(b'IKCFG_ED', start)]).splitlines()
    for option in (b'CONFIG_QUOTA=y', b'CONFIG_QFMT_V2=y', b'CONFIG_VIRTIO_PCI=y', b'CONFIG_DRM_VIRTIO_GPU=y',
                   b'CONFIG_VIRTIO_INPUT=y'):
        require(option in config, f'Missing kernel option: {option.decode()}')
    return sha


def module_commands(work):
    modules = KERNEL_BUNDLE / 'lib/modules' / KERNEL_RELEASE
    lab.file_check(modules / 'modules.dep')
    root_dest = f'/lib/modules/{KERNEL_RELEASE}'
    commands = [f'mkdir {root_dest}']
    checks = []
    for folder, dirs, names in os.walk(modules):
        base = Path(folder)
        dirs.sort()
        for name in sorted(dirs + names):
            path = base / name
            if path.is_symlink():
                require(path.parent == modules and name in ('build', 'source'), f'Unexpected module symlink: {path}')
                if name in dirs:
                    dirs.remove(name)
                continue
            rel = path.relative_to(modules)
            dest = f'{root_dest}/{rel}'
            if path.is_dir():
                commands.append(f'mkdir {dest}')
            else:
                commands.append(f'write {path} {dest}')
                commands += [f'set_inode_field {dest} uid 0', f'set_inode_field {dest} gid 0',
                             f'set_inode_field {dest} mode 0100644']
                if name in ('modules.dep', 'tpm_vtpm_proxy.ko.zst', 'dm-thin-pool.ko.zst', 'squashfs.ko.zst'):
                    checks.append((dest, path))
    require(len(checks) == 4, 'Missing kernel module readback targets')
    return commands, checks


def make_root(work, stage):
    root = work / 'instrumented-rootfs.img'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', ROOT_IMAGE, root], timeout=600)
    lab.file_check(root)
    require(root.stat().st_nlink == 1 and not root.samefile(ROOT_IMAGE), 'Root image is not independent')
    commands, checks = module_commands(work)
    stage_dirs = sorted(p for p in stage.rglob('*') if p.is_dir())
    for directory in stage_dirs:
        dest = '/opt/google/chrome/' + str(directory.relative_to(stage))
        if not debugfs_exists(root, dest):
            commands.append(f'mkdir {dest}')
    for path in sorted(p for p in stage.rglob('*') if p.is_file() and not p.is_symlink()):
        dest = '/opt/google/chrome/' + str(path.relative_to(stage))
        if debugfs_exists(root, dest):
            commands.append(f'rm {dest}')
        commands.append(f'write {path} {dest}')
        mode = stat.S_IMODE(path.stat().st_mode)
        commands += [f'set_inode_field {dest} uid 0', f'set_inode_field {dest} gid 0',
                     f'set_inode_field {dest} mode 0{0o100000 | mode:o}']
        if path.name in ('chrome', 'chrome_crashpad_handler', 'mojo_proxy', 'libEGL.so', 'libGLESv2.so',
                         'snapshot_blob.bin', 'icudtl.dat', 'resources.pak', 'chrome_100_percent.pak',
                         'chrome_200_percent.pak', 'keyboard_resources.pak'):
            checks.append((dest, path))
    script = work / 'chrome-debugfs.txt'
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    output = lab.run(['debugfs', '-w', '-f', script, root], work / 'chrome-debugfs.log', timeout=1200)
    require(not re.search(r'File not found|No such file|File exists|Ext2 error', output),
            f'Unexpected debugfs errors: {output[-2000:]}')
    for dest, expected in checks:
        extracted = work / ('readback-' + dest.replace('/', '_'))
        lab.run(['debugfs', '-R', f'dump {dest} {extracted}', root], timeout=300)
        require(lab.digest(extracted) == lab.digest(expected), f'Readback mismatch: {dest}')
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck.log', timeout=600)
    stats = lab.run(['dumpe2fs', '-h', root], work / 'root-dumpe2fs.log', timeout=120)
    free = re.search(r'^Free blocks:\s+(\d+)', stats, re.M)
    require(free and int(free.group(1)) > 4096, 'Root filesystem has too little free space')
    return root, lab.digest(root), int(free.group(1))


def make_disk(work, root, root_hash, template):
    mapping = template['cases']['layout-state']
    disk_src = DISK_TEMPLATE
    folder = work / 'layout-state'
    folder.mkdir()
    disk = folder / 'lab-only.raw'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', disk_src, disk], timeout=600)
    lab.file_check(disk)
    require(disk.stat().st_size == DISK_BYTES and disk.stat().st_nlink == 1 and not disk.samefile(disk_src),
            'Lab disk image is not independent')
    table = json.loads(lab.run(['sfdisk', '--json', disk], folder / 'gpt.json'))['partitiontable']
    selected = {item['name']: item for item in table['partitions']}
    require(table.get('sectorsize') == 512 and set(selected) == {'linux', 'STATE'} and
            selected['linux']['start'] == 2048 and selected['linux']['size'] * 512 == root.stat().st_size and
            selected['STATE']['start'] == mapping['p1_start_sector'], 'Template partition verification failed')
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=600)
    require(lab.digest(disk, 1024**2, root.stat().st_size) == root_hash, 'VM disk root readback differs')
    return disk, mapping


def ppm_info(path):
    data = path.read_bytes()
    header = re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s', data)
    require(header is not None, f'Bad PPM: {path}')
    width, height = map(int, header.groups())
    pixels = data[header.end():]
    require(len(pixels) == width * height * 3, f'Bad PPM payload: {path}')
    step = max(1, (width * height) // 20000)
    colors = set()
    total = 0
    count = 0
    for index in range(0, width * height, step):
        rgb = pixels[index * 3:index * 3 + 3]
        colors.add(rgb)
        total += rgb[0] + rgb[1] + rgb[2]
        count += 1
    center = ((height // 2) * width + width // 2) * 3
    return {'width': width, 'height': height, 'sha256': hashlib.sha256(data).hexdigest(),
            'sample_colors': len(colors), 'mean_rgb_sum': round(total / (count * 3), 2),
            'center_rgb': pixels[center:center + 3].hex()}


def boot_display(work, disk, kernel, timeout, smp=2, memory=2560, shot_interval=4, cpu='cortex-a76'):
    frames_dir = work / 'frames'
    frames_dir.mkdir()
    serial = work / 'serial-cortex-a76.log'
    qemu_log = work / 'qemu.log'
    with tempfile.TemporaryDirectory(prefix='r150chrome-') as directory:
        endpoint = Path(directory) / 'qmp.sock'
        args = [str(PREFIX / 'usr/bin/qemu-system-aarch64'), '-L', str(PREFIX / 'usr/share/qemu'),
                '-machine', 'virt,gic-version=3', '-accel', 'tcg,thread=multi', '-cpu', cpu,
                '-smp', str(smp), '-m', str(memory), '-nodefaults', '-no-user-config', '-nic', 'none',
                '-display', 'none', '-serial', f'file:{serial}', '-monitor', 'none', '-no-reboot',
                '-qmp', f'unix:{endpoint},server=on,wait=off',
                '-device', 'ich9-ahci,id=lab-ahci',
                '-drive', f'file={disk},format=raw,if=none,id=lab-disk,snapshot=on',
                '-device', 'ide-hd,drive=lab-disk,bus=lab-ahci.0',
                '-device', 'virtio-gpu-pci,id=lab-gpu', '-device', 'virtio-keyboard-pci,id=lab-keyboard',
                '-device', 'virtio-tablet-pci,id=lab-tablet',
                '-kernel', str(kernel),
                '-append', 'console=ttyAMA0,115200 root=PARTLABEL=linux rw rootwait init=/sbin/init '
                           'clk_ignore_unused pd_ignore_unused loglevel=7 sysctl.kernel.print_fatal_signals=1 acpi=off']
        env = {'PATH': '/usr/bin:/bin', 'HOME': str(work), 'TMPDIR': str(disk.parent), 'LC_ALL': 'C',
               'LD_LIBRARY_PATH': str(PREFIX / 'usr/lib/x86_64-linux-gnu'),
               'QEMU_MODULE_DIR': str(PREFIX / 'usr/lib/x86_64-linux-gnu/qemu')}
        edges = (lab.digest(disk, 0, 34 * 512), lab.digest(disk, DISK_BYTES - 34 * 512, 34 * 512))
        with qemu_log.open('xb') as log:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    env=env, cwd=work)
            frames = []
            input_events = []
            status = None
            try:
                with connect(proc, endpoint) as sock, sock.makefile('rwb', buffering=0) as qmp:
                    greeting = json.loads(qmp.readline())
                    command(qmp, 1, 'qmp_capabilities')
                    start = time.monotonic()
                    next_shot = start + 4
                    shot_id = 0
                    last_hash = None
                    ui_time = None
                    input_done = False
                    while time.monotonic() - start < timeout and proc.poll() is None:
                        text = serial.read_text(errors='replace') if serial.exists() else ''
                        if 'ELISH_LAB event=started job=ui' in text and ui_time is None:
                            ui_time = time.monotonic()
                        if re.search(r'Kernel panic|reboot: Restarting system', text):
                            break
                        now = time.monotonic()
                        if now >= next_shot:
                            shot_id += 1
                            path = frames_dir / f'frame-{shot_id:03d}.ppm'
                            try:
                                command(qmp, 1000 + shot_id, 'screendump', filename=str(path))
                                info = ppm_info(path)
                                info.update({'id': shot_id, 't': round(now - start, 1)})
                                if info['sha256'] != last_hash:
                                    frames.append(info)
                                    last_hash = info['sha256']
                            except Exception as error:
                                (work / 'screendump-errors.log').open('a').write(f'{shot_id}: {error}\n')
                            next_shot = now + shot_interval
                        if ui_time is not None and not input_done and now - ui_time > 20:
                            input_done = True
                            before = frames_dir / 'input-before.ppm'
                            command(qmp, 2001, 'screendump', filename=str(before))
                            before_info = ppm_info(before)
                            events = [
                                ('key-tab-down', {'type': 'key', 'data': {'down': True, 'key': {'type': 'qcode', 'data': 'tab'}}}),
                                ('key-tab-up', {'type': 'key', 'data': {'down': False, 'key': {'type': 'qcode', 'data': 'tab'}}}),
                                ('key-enter-down', {'type': 'key', 'data': {'down': True, 'key': {'type': 'qcode', 'data': 'ret'}}}),
                                ('key-enter-up', {'type': 'key', 'data': {'down': False, 'key': {'type': 'qcode', 'data': 'ret'}}}),
                                ('pointer-x', {'type': 'abs', 'data': {'axis': 'x', 'value': 18000}}),
                                ('pointer-y', {'type': 'abs', 'data': {'axis': 'y', 'value': 22000}}),
                                ('button-down', {'type': 'btn', 'data': {'down': True, 'button': 'left'}}),
                                ('button-up', {'type': 'btn', 'data': {'down': False, 'button': 'left'}}),
                            ]
                            for index, (name, event) in enumerate(events):
                                command(qmp, 2100 + index, 'input-send-event', events=[event])
                                time.sleep(0.15)
                            time.sleep(1.5)
                            after = frames_dir / 'input-after.ppm'
                            command(qmp, 2201, 'screendump', filename=str(after))
                            after_info = ppm_info(after)
                            input_events = [{'before': before_info, 'after': after_info,
                                             'changed': before_info['sha256'] != after_info['sha256']}]
                        time.sleep(0.2)
                    try:
                        command(qmp, 9999, 'quit')
                    except Exception:
                        pass
                try:
                    status = proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    status = None
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                    status = proc.returncode
        require(edges == (lab.digest(disk, 0, 34 * 512), lab.digest(disk, DISK_BYTES - 34 * 512, 34 * 512)),
                'The guest wrote the base GPT')
    text = serial.read_text(encoding='utf-8', errors='replace') if serial.exists() else ''
    evidence = {
        'rootfs_mounted': 'VFS: Mounted root (ext4 filesystem)' in text,
        'stateful_ext4_mount': bool(re.search(r'EXT4-fs \(sda1\): mounted filesystem', text)),
        'stateful_mount_seen': bool(re.search(r'ELISH_LAB mount .+ /mnt/stateful_partition ', text)),
        'var_home_mount_seen': 'ELISH_LAB mount-watch state=1 var=1 chronos=1' in text,
        'tpm_device_seen': bool(re.search(r'^ELISH_LAB mount-watch .*\btpm=1\s*$', text, re.M)),
        'ui_started_event': bool(re.search(r'ELISH_LAB event=started job=ui\s*$', text, re.M)),
        'chrome_fatal_signals': sorted({int(sig) for sig in re.findall(r'chrome: chrome: potentially unexpected fatal signal (\d+)', text)}),
        'illegal_instruction_tasks': sorted(set(re.findall(r'do_el0_undef[^\n]* comm=([^ ]+)', text))),
        'self_repair': 'chromeos-boot-alert: self_repair' in text,
        'restart': 'reboot: Restarting system' in text,
        'base_gpt_unchanged': True,
        'display_driver_seen': 'virtio_gpu' in text or 'virtio-gpu' in text,
        'gbm_or_ozone_errors': sorted(set(re.findall(r'^.*(?:GBM|gbm|Ozone|ozone|EGL|GLES|Vulkan|vulkan).*(?:error|Error|fail|Fail|unsupported|not found).*$', text, re.M)))[:20],
    }
    return {'qemu_status': status, 'serial': str(serial), 'frames': frames, 'input': input_events,
            'evidence': evidence, 'qemu_log': str(qemu_log), 'serial_bytes': len(text)}


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    lab.file_check(OUT / 'chrome')
    load_segments(OUT / 'chrome')
    kernel_sha = verify_kernel()
    lab.file_check(ROOT_IMAGE)
    lab.file_check(DISK_TEMPLATE)
    template = json.loads((TEMPLATE / 'disk-layouts.json').read_text())
    mapping = template['cases']['layout-state']
    require(mapping['root_partition'] == 36 and mapping['root_start_sector'] == 2048 and mapping['p1'] == 'STATE',
            'Wrong template geometry')
    work = Path(tempfile.mkdtemp(prefix='ab-chrome-', dir=lab.LAB))
    print(f'Chrome isolated boot directory: {work}', flush=True)
    stage = stage_chrome(work)
    records = strip_stage(stage, work)
    scanned = scan_rcpc(stage, work)
    print(f'Staged {len(records)} files; RCpc scan clean for {len(scanned)} binaries', flush=True)
    root, root_sha, free_blocks = make_root(work, stage)
    disk, mapping = make_disk(work, root, root_sha, template)
    layouts = {**template, 'kernel': str(KERNEL), 'kernel_sha256': kernel_sha, 'kernelrelease': KERNEL_RELEASE,
               'cases': {'layout-state': {**mapping, 'disk': str(disk), 'root_sha256': root_sha,
                                           'template': str(DISK_TEMPLATE)}},
               'chrome': {'sha256': lab.digest(stage / 'chrome'), 'staged_files': len(records),
                          'root_free_blocks': free_blocks}}
    (work / 'disk-layouts.json').write_text(json.dumps(layouts, indent=2) + '\n')
    result = boot_display(work, disk, KERNEL, 720)
    (work / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['evidence'], ensure_ascii=False), flush=True)
    print(f'Frames: {len(result["frames"])}; input: {result["input"]}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
