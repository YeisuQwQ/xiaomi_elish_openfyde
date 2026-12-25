import contextlib
import hashlib
import json
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from elftools.elf.elffile import ELFFile


PORT = Path('/home/yeisu/chromaos-port')
BUILD = PORT / 'platform2-build-r150'
ROOT = PORT / 'xiaomi-elish-linux/build/fw-work/rootfs'
GROUP = ('glib', 'gobject', 'gmodule', 'gthread', 'gio')
FLAGGED = re.compile(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|ldapr|xpaci|xpacd)\w*\b.*', re.M)
MAPPED = re.compile(r'^\s*(\S+)\s*=>\s*(/[^\n]+?)\s+\(0x[0-9a-f]+\)', re.M)
BAD_LOADER = re.compile(r'not found|undefined symbol|cannot open|cannot load|wrong ELF|illegal instruction', re.I)
COMPILER_HELPERS = {'__cmptf2', '__eqtf2', '__extenddftf2', '__fixtfdi', '__fixunstfdi', '__fixunstfsi',
                    '__floatditf', '__floatsitf', '__floatunsitf', '__getf2', '__gttf2', '__letf2', '__lttf2',
                    '__netf2', '__trunctfdf2', '__unordtf2', '__udivmodti4', '__udivti3', '__divtf3'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def record_run(report, name, command, env, text=None, timeout=30, acceptable=(0,)):
    proc = subprocess.run(list(map(str, command)), env=env, input=text, text=True, errors='replace',
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    (report / f'{name}.log').write_text(proc.stdout, encoding='utf-8')
    require(acceptable is None or proc.returncode in acceptable, f'{name}: exit {proc.returncode}: {proc.stdout[-1700:]}')
    return proc


def elf_info(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        require(elf.elfclass == 64 and elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN', path)
        tags = list(elf.get_section_by_name('.dynamic').iter_tags())
        exports = {}
        symbols = elf.get_section_by_name('.dynsym')
        versyms = elf.get_section_by_name('.gnu.version')
        version_section = elf.get_section_by_name('.gnu.version_d')
        versions = {}
        if version_section:
            for version, names in version_section.iter_versions():
                versions[version['vd_ndx']] = next(names).name
        for idx, sym in enumerate(symbols.iter_symbols()):
            if sym['st_shndx'] == 'SHN_UNDEF' or not sym.name or sym['st_info']['bind'] not in ('STB_GLOBAL', 'STB_WEAK', 'STB_LOOS'):
                continue
            if sym['st_other']['visibility'] not in ('STV_DEFAULT', 'STV_PROTECTED'):
                continue
            number = versyms.get_symbol(idx)['ndx'] if versyms else None
            suffix = ''
            if isinstance(number, int) and (number & 0x7fff) in versions:
                suffix = ('@' if number & 0x8000 else '@@') + versions[number & 0x7fff]
            kind = sym['st_info']['type']
            exports[sym.name + suffix] = (kind, sym['st_size'] if kind in ('STT_OBJECT', 'STT_TLS') else None)
        return ({tag.soname for tag in tags if tag.entry.d_tag == 'DT_SONAME'},
                {tag.needed for tag in tags if tag.entry.d_tag == 'DT_NEEDED'},
                {tag.entry.d_tag for tag in tags if tag.entry.d_tag in ('DT_RPATH', 'DT_RUNPATH')}, exports)


def check_elf(work):
    results = {}
    providers = elf_info(ROOT / 'usr/lib64/libgcc_s.so.1')[3]
    supplied = {name.split('@', 1)[0] for name in providers}
    for name in GROUP:
        soname = f'lib{name}-2.0.so.0'
        filename = f'{soname}.7600.4'
        library = work / 'stage' / filename
        old = elf_info(ROOT / 'usr/lib64' / filename)
        new = elf_info(library)
        require(old[0] == new[0] == {soname} and not new[2], (soname, new[:3]))
        runtime_libc = {'libc.so.6', 'ld-linux-aarch64.so.1'}
        require((old[1] - {'ld-linux-aarch64.so.1'}) <= new[1] <= (old[1] | runtime_libc),
                f'{soname} dependency mismatch: original={sorted(old[1])} new={sorted(new[1])}')
        changed = {symbol for symbol, shape in old[3].items() if new[3].get(symbol) != shape}
        require(changed <= COMPILER_HELPERS & supplied, f'{soname} missing or changed symbols: {sorted(changed)}')
        original = work / 'build' / name / filename
        with original.open('rb') as a, library.open('rb') as b:
            src_elf, staged_elf = ELFFile(a), ELFFile(b)
            for section in src_elf.iter_sections():
                if int(section['sh_flags']) & 4:
                    staged = staged_elf.get_section_by_name(section.name)
                    require(staged and staged['sh_addr'] == section['sh_addr'] and staged.data() == section.data(),
                            (library.name, section.name))
        asm = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', original], text=True)
        hits = FLAGGED.findall(asm)
        require(not hits, f'{library.name}: {hits[:8]}')
        results[soname] = {'export_count': len(new[3]), 'compared_exports': len(old[3]),
                           'missing_compiler_helpers': sorted(changed), 'needed': sorted(new[1]),
                           'added_needed': sorted(new[1] - old[1]),
                           'sha256': hashlib.sha256(library.read_bytes()).hexdigest()}
        print(f'{soname}: original exports retained apart from {len(changed)} compiler helpers', flush=True)
    return results


@contextlib.contextmanager
def temporary_bus(scratch, env):
    daemon = shutil.which('dbus-daemon', path=env['PATH'])
    require(daemon, 'Host dbus-daemon missing')
    address = f'unix:path={scratch}/bus'
    proc = subprocess.Popen([daemon, '--session', '--nofork', '--nopidfile', f'--address={address}', '--print-address=1'],
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True)
    try:
        import selectors

        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            require(bool(selector.select(timeout=8)), 'Private session bus did not start')
        actual = proc.stdout.readline().strip()
        require(actual.startswith(address + ',guid='), f'Unexpected private bus address: {actual}')
        yield actual
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.communicate(timeout=8)


def check_runtime(work, metadata):
    stage = work / 'stage'
    report = work / 'runtime'
    report.mkdir(exist_ok=True)
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(report), 'LC_ALL': 'C.UTF-8', 'G_DEBUG': 'fatal-warnings'}
    qemu = ['qemu-aarch64', '-cpu', 'cortex-a76', '-L', ROOT]
    loader = ROOT / 'lib64/ld-linux-aarch64.so.1'
    runtime = f'{ROOT}/lib64:{ROOT}/usr/lib64'
    boot = [loader, '--inhibit-cache', '--library-path', f'{stage}:{runtime}']
    for program in ('usr/bin/gdbus', 'sbin/session_manager', 'usr/bin/pango-view', 'usr/bin/shill',
                    'usr/bin/bootsplash', 'opt/google/chrome/chrome'):
        filename = ROOT / program
        logname = filename.name + '-loader'
        trace = record_run(report, logname, [*qemu, '-E', 'LD_TRACE_LOADED_OBJECTS=1', '-E', 'LD_WARN=yes',
                                               '-E', 'LD_BIND_NOW=1', *boot, filename], env).stdout
        require(not BAD_LOADER.search(trace), f'Bad dynamic resolution: {logname}')
        mapped = {name: Path(path).resolve(strict=True) for name, path in MAPPED.findall(trace)}
        require(mapped and all(path.is_relative_to(ROOT) or path.parent == stage for path in mapped.values()), logname)
        require('libffi.so.7' not in mapped, f'Unexpected FFI ABI: {logname}')
        for soname in mapped.keys() & metadata.keys():
            require(mapped[soname] == (stage / soname).resolve(strict=True), f'{logname} did not use staged {soname}')
        if filename.name == 'gdbus':
            require({'libgio-2.0.so.0', 'libglib-2.0.so.0'} <= mapped.keys(), logname)
    with tempfile.TemporaryDirectory(prefix='elish-gdbus-') as temp:
        scratch = Path(temp)
        with temporary_bus(scratch, env) as address:
            args = [ROOT / 'usr/bin/gdbus', 'call', '--session', '--timeout', '8', '--dest',
                    'org.freedesktop.DBus', '--object-path', '/org/freedesktop/DBus', '--method',
                    'org.freedesktop.DBus.ListNames']
            bus_env = {**env, 'HOME': str(scratch), 'DBUS_SESSION_BUS_ADDRESS': address}
            original = record_run(report, 'original-gdbus-call', [*qemu, loader, '--inhibit-cache', '--library-path',
                                                               runtime, *args], bus_env, acceptable=None)
            rebuilt = record_run(report, 'candidate-gdbus-call', [*qemu, *boot, *args], bus_env)
            require('org.freedesktop.DBus' in rebuilt.stdout, rebuilt.stdout)
            wait_args = [ROOT / 'usr/bin/gdbus', 'wait', '--session', '--timeout=8', 'org.freedesktop.DBus']
            wait_original = record_run(report, 'original-gdbus-wait', [*qemu, loader, '--inhibit-cache', '--library-path',
                                                                     runtime, *wait_args], bus_env, acceptable=None)
            record_run(report, 'candidate-gdbus-wait', [*qemu, *boot, *wait_args], bus_env)
    print(f'GDBus on a private bus: original call={original.returncode}, wait={wait_original.returncode}; new call and event loop passed', flush=True)
    return {'original_call_exit': original.returncode, 'original_wait_exit': wait_original.returncode,
            'candidate_call_exit': 0, 'candidate_wait_exit': 0}


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    work = Path(sys.argv[1]).resolve(strict=True)
    require(work.parent == BUILD and work.name.startswith('glib-r150.'), 'Refusing non-lab build')
    stage = work / 'stage'
    metadata = check_elf(work)
    runtime = check_runtime(work, metadata)
    (work / 'verification.json').write_text(json.dumps({'libraries': metadata, 'runtime': runtime}, indent=2) + '\n', encoding='utf-8')
    with (stage / 'VERIFIED.sha256').open('x', encoding='ascii') as stream:
        for soname, details in metadata.items():
            stream.write(f"{details['sha256']}  {soname}.7600.4\n")


if __name__ == '__main__':
    main()
