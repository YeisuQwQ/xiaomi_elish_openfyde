import json
import re
import subprocess
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile

import elish_stateful_lab as lab


SDK = Path('/mnt/elish-r150-build')
BUILD = SDK / 'r150/libchrome-sdk.qh2cdkaz'
VERIFIED = BUILD / 'mojo-verification.j2XSPDlS'
TEMPLATE = lab.LAB / 'ab-nay6youl'
ROOT_IMAGE = lab.LAB / 'ab-qlb_rshu/instrumented-rootfs.img'
REFERENCE = lab.PROJECT / 'build/fw-work/rootfs'
GLIB = lab.LAB.parent / 'glib-r150.6GYIGHtM/stage'
OPENSSL = lab.LAB / 'openssl-lab.RneIqJff/stage'
NAMES = ('libbase-core.so', 'libbase-crypto.so', 'libbase-dbus.so', 'libbase-policy.so', 'libmojo.so')


def alloc_info(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        lab.require(elf.elfclass == 64 and elf['e_machine'] == 'EM_AARCH64', path)
        sections = {s.name: (s['sh_addr'], s['sh_size'], None if s['sh_type'] == 'SHT_NOBITS' else s.data())
                    for s in elf.iter_sections() if s['sh_flags'] & 2}
        soname = [t.soname for t in elf.get_section_by_name('.dynamic').iter_tags() if t.entry.d_tag == 'DT_SONAME']
        return sections, soname


def check_consumers(work, stage):
    search = ':'.join(map(str, (stage, GLIB, OPENSSL, REFERENCE / 'lib64', REFERENCE / 'usr/lib64')))
    env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'HOME': str(work), 'LD_WARN': 'yes'}
    mapped_mojo = False
    for program in ('sbin/crash_reporter', 'sbin/session_manager', 'usr/bin/shill',
                    'usr/bin/process_killer', 'usr/bin/bootsplash', 'opt/google/chrome/chrome'):
        path = REFERENCE / program
        if not path.is_file():
            continue
        proc = subprocess.run(['qemu-aarch64', '-cpu', 'cortex-a76', '-L', str(REFERENCE),
                               '-E', 'LD_TRACE_LOADED_OBJECTS=1', '-E', 'LD_WARN=yes', '-E', 'LD_BIND_NOW=1',
                               str(REFERENCE / 'lib64/ld-linux-aarch64.so.1'), '--inhibit-cache',
                               '--library-path', search, str(path)], env=env, cwd=work, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45)
        name = path.name
        (work / (name + '-loader.log')).write_text(proc.stdout)
        lab.require(proc.returncode == 0 and not re.search(r'not found|undefined symbol|cannot open|cannot load', proc.stdout, re.I),
                    f'Loader failed for {program}: {proc.stdout[-2500:]}')
        entries = {so: Path(dst).resolve(strict=True) for so, dst in re.findall(
            r'^\s*(\S+)\s*=>\s*(/[^\n]+?)\s+\(0x[0-9a-f]+\)', proc.stdout, re.M)}
        lab.require(bool(entries), f'No loader mapping for {program}')
        for so in entries.keys() & set(NAMES):
            lab.require(entries[so] == stage / so, f'{name} selected unexpected {so}')
        mapped_mojo |= 'libmojo.so' in entries
    lab.require(mapped_mojo, 'No tested guest program selected staged Mojo')


def main():
    lab.require(lab.run(['findmnt', '-n', '-o', 'UUID', '--mountpoint', SDK]).strip() ==
                '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2', 'Expected the E-drive build volume')
    lab.file_check(VERIFIED / 'abi.json')
    results = json.loads((VERIFIED / 'abi.json').read_text())
    lab.require(results['direct_consumers_checked'] >= 276 and not any(results[key] for key in
                ('unbuilt_libraries', 'possibly_unresolved_direct', 'possibly_unresolved_indirect', 'added_dependencies')),
                'Mojo cohort did not pass ABI review')
    lab.require(set(results['libraries']) == set(NAMES) and all(not details['missing_or_changed'] and not details['isa_flags']
                for details in results['libraries'].values()), 'Unverified Mojo cohort')
    lab.require((VERIFIED / 'original-exit.txt').read_text().strip() == '132' and
                (VERIFIED / 'rebuilt-exit.txt').read_text().strip() == '0' and
                'Mojo IPCz message-pipe roundtrip passed' in (VERIFIED / 'rebuilt-probe.txt').read_text(),
                'Original/rebuilt IPCz roundtrip evidence missing')
    template = json.loads((TEMPLATE / 'disk-layouts.json').read_text())
    mapping = template['cases']['layout-state']
    disk_src = TEMPLATE / 'layout-state/lab-only.raw'
    kernel = Path(template['kernel'])
    lab.validate_kernel(kernel)
    lab.file_check(ROOT_IMAGE)
    lab.file_check(disk_src)
    lab.require(disk_src.stat().st_size == lab.DISK_BYTES and str(disk_src) == mapping['disk'] and
                mapping['root_partition'] == 36 and mapping['root_start_sector'] == 2048 and mapping['p1'] == 'STATE',
                'Wrong template geometry')
    lab.require(lab.digest(ROOT_IMAGE) == mapping['root_sha256'] and lab.digest(kernel) == template['kernel_sha256'],
                'Template root/kernel digest differs')

    work = Path(tempfile.mkdtemp(prefix='ab-mojo-', dir=lab.LAB))
    print(f'Mojo isolated boot directory: {work}', flush=True)
    stage = work / 'mojo-libs'
    stage.mkdir()
    for name in NAMES:
        source = BUILD / 'out/aarch64/lib' / name
        lab.file_check(source)
        lab.require(lab.digest(source) == results['libraries'][name]['sha256'], f'Build changed after ABI check: {name}')
        out = stage / name
        lab.run(['llvm-strip', '--strip-debug', '-o', out, source])
        before, after = alloc_info(source), alloc_info(out)
        lab.require(before == after and after[1] == [name], f'Strip changed loaded sections: {name}')
    check_consumers(work, stage)
    root = work / 'instrumented-rootfs.img'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', ROOT_IMAGE, root], timeout=320)
    lab.file_check(root)
    lab.require(root.stat().st_nlink == 1 and not root.samefile(ROOT_IMAGE), 'Root image is not independent')
    edits = []
    for name in NAMES:
        target = f'/usr/lib64/{name}'
        prior = lab.run(['debugfs', '-R', f'stat {target}', root])
        lab.require('Type: regular' in prior and re.search(r'\bLinks:\s+1\b', prior) and
                    re.search(r'\bMode:\s+0755\b', prior) and re.search(r'File ACL:\s+0\b', prior), prior)
        lab.require('Extended attributes:' not in lab.run(['debugfs', '-R', f'ea_list {target}', root]), target)
        edits.extend((f'rm {target}', f'write {stage / name} {target}', f'set_inode_field {target} mode 0100755'))
    commands = work / 'mojo-debugfs.txt'
    commands.write_text('\n'.join(edits) + '\n')
    lab.run(['debugfs', '-w', '-f', commands, root], work / 'mojo-debugfs.log', timeout=320)
    for name in NAMES:
        readback = work / (name + '.readback')
        lab.run(['debugfs', '-R', f'dump /usr/lib64/{name} {readback}', root])
        lab.require(lab.digest(readback) == lab.digest(stage / name), name)
    lab.run(['e2fsck', '-fn', root], work / 'root-fsck.log', timeout=240)
    root_sha = lab.digest(root)

    folder = work / 'layout-state'
    folder.mkdir()
    disk = folder / 'lab-only.raw'
    lab.run(['cp', '--reflink=auto', '--sparse=always', '--', disk_src, disk], timeout=320)
    lab.file_check(disk)
    lab.require(disk.stat().st_size == lab.DISK_BYTES and disk.stat().st_nlink == 1 and not disk.samefile(disk_src),
                'Lab disk image is not independent')
    table = json.loads(lab.run(['sfdisk', '--json', disk], folder / 'gpt.json'))['partitiontable']
    selected = {item['name']: item for item in table['partitions']}
    lab.require(table.get('sectorsize') == 512 and set(selected) == {'linux', 'STATE'} and
                selected['linux']['start'] == 2048 and selected['linux']['size'] * 512 == root.stat().st_size and
                selected['STATE']['start'] == mapping['p1_start_sector'], 'Template partition verification failed')
    lab.run(['dd', f'if={root}', f'of={disk}', 'bs=1M', 'seek=1', 'conv=notrunc,fsync', 'status=none'], timeout=320)
    lab.require(lab.digest(disk, 1024**2, root.stat().st_size) == root_sha, 'VM disk root readback differs')
    (work / 'disk-layouts.json').write_text(json.dumps({**template,
        'cases': {'layout-state': {**mapping, 'disk': str(disk), 'root_sha256': root_sha, 'template': str(disk_src)}},
        'mojo_sha256': {name: lab.digest(stage / name) for name in NAMES}}, indent=2) + '\n')
    result = lab.boot(work, 'layout-state', 'cortex-a76', kernel, 260)
    trace = Path(result['log']).read_text(errors='replace')
    baseline = (TEMPLATE / 'layout-state/serial-cortex-a76.log').read_text(errors='replace')
    signature = r'ELISH-DEBUG: fault at libmojo\.so\['
    result['mojo_faults_before'] = len(re.findall(signature, baseline))
    result['mojo_faults_after'] = len(re.findall(signature, trace))
    (work / 'boot-cortex-a76.json').write_text(json.dumps([result], indent=2) + '\n')
    print(f'Mojo faults before/after: {result["mojo_faults_before"]}/{result["mojo_faults_after"]}', flush=True)
    return int(not result['evidence']['ui_started_event'] or result['mojo_faults_after'] != 0)


if __name__ == '__main__':
    raise SystemExit(main())
