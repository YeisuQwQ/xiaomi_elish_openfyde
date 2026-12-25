import argparse
import json
import os
import re
import resource
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path
from xml.sax.saxutils import escape

from elftools.elf.elffile import ELFFile


def fault_location(output):
    files = {}
    mappings = []
    for line in output.splitlines():
        opened = re.search(r'\b(?:openat|open)\((?:[^,"]+,)?"([^"]+)".*\)\s*=\s*(\d+)\s*$', line)
        if opened:
            files[int(opened[2])] = opened[1]
        closed = re.search(r'\bclose\((\d+)\)\s*=\s*0\s*$', line)
        if closed:
            files.pop(int(closed[1]), None)
        mapped = re.search(r'\bmmap\([^,]+,([^,]+),([^,]+),[^,]+,(-?\d+),([^)]+)\)\s*=\s*(0x[\da-f]+)', line)
        if mapped and mapped[3] != '-1' and 'PROT_EXEC' in mapped[2]:
            path = files.get(int(mapped[3]))
            if path:
                addr = int(mapped[5], 16)
                mappings.append((addr, addr + int(mapped[1], 0), int(mapped[4], 0), Path(path)))
        fault = re.search(r'SIGILL.*si_addr=(0x[\da-f]+)', line)
        if fault:
            address = int(fault[1], 16)
            for start, stop, offset, path in reversed(mappings):
                if not start <= address < stop:
                    continue
                offset += address - start
                try:
                    with path.open('rb') as stream:
                        elf = ELFFile(stream)
                        for part in elf.iter_segments(type='PT_LOAD'):
                            if part['p_offset'] <= offset < part['p_offset'] + part['p_filesz']:
                                va = part['p_vaddr'] + offset - part['p_offset']
                                stream.seek(offset)
                                opcode = int.from_bytes(stream.read(4), 'little')
                                return {'path': str(path), 'address': hex(address),
                                        'elf_vaddr': hex(va), 'file_offset': hex(offset),
                                        'word': f'{opcode:08x}'}
                except OSError:
                    break
            return {'address': hex(address)}
    return {}


def png_size(path):
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Missing PNG signature')
    off = 8
    pixels = bytearray()
    width = height = depth = color = interlace = 0
    while off + 12 <= len(data):
        size, kind = struct.unpack_from('>I4s', data, off)
        chunk = data[off + 8:off + 8 + size]
        if zlib.crc32(kind + chunk) != struct.unpack_from('>I', data, off + 8 + size)[0]:
            raise ValueError('Invalid PNG checksum')
        off += 12 + size
        if kind == b'IHDR':
            width, height, depth, color, _, _, interlace = struct.unpack('>2I5B', chunk)
        elif kind == b'IDAT':
            pixels.extend(chunk)
        elif kind == b'IEND' and off == len(data):
            channels = {2: 3, 6: 4}.get(color)
            if not channels or depth != 8 or interlace or min(width, height) < 8:
                raise ValueError('Unexpected Cairo PNG format')
            stride = 1 + channels * width
            rows = zlib.decompress(pixels)
            if len(rows) != stride * height or not any(rows[i + 1:i + stride].strip(b'\x00') for i in range(stride, len(rows), stride)):
                raise ValueError('Unexpected or empty PNG image data')
            return width, height
    raise ValueError('Missing PNG end chunk')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--fontconfig', type=Path)
    parser.add_argument('--library-dir', type=Path)
    options = parser.parse_args()
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    port = Path('/home/yeisu/chromaos-port')
    root = port / 'xiaomi-elish-linux/build/fw-work/rootfs'
    build = port / 'platform2-build-r150'
    glib = port / 'glib-2.76.4'
    glib_build = glib / 'build'
    base = root / 'usr/lib64'
    replacement = {
        'libbase-core.so': build / 'out/aarch64/lib/libbase-core.so',
        'libre2.so.11': build / 'staging-re2/libre2.so.11',
        'libgobject-2.0.so.0': port / 'aarch64-link/libgobject-2.0.so.0.7600.4',
        'libffi.so.7': glib_build / 'subprojects/libffi/src/libffi.so.7.1.0',
    }
    if options.fontconfig is not None:
        replacement['libfontconfig.so.1'] = options.fontconfig.resolve(strict=True)
    if options.library_dir is not None:
        staging = options.library_dir.resolve(strict=True)
        for path in sorted(staging.iterdir()):
            if path.is_file() and re.fullmatch(r'lib[\w.+-]+\.so(?:\.[0-9]+)*', path.name):
                with path.open('rb') as stream:
                    elf = ELFFile(stream)
                    tags = elf.get_section_by_name('.dynamic').iter_tags()
                    if elf['e_machine'] != 'EM_AARCH64' or not any(t.entry.d_tag == 'DT_SONAME' and t.soname == path.name for t in tags):
                        raise ValueError(f'Unexpected staged ELF or SONAME: {path}')
                replacement[path.name] = path.resolve(strict=True)
    with replacement['libgobject-2.0.so.0'].open('rb') as stream:
        dynamic = ELFFile(stream).get_section_by_name('.dynamic')
        ffi = {tag.needed for tag in dynamic.iter_tags()
               if tag.entry.d_tag == 'DT_NEEDED' and tag.needed.startswith('libffi.so.')}
    if len(ffi) != 1 or not ffi <= {'libffi.so.6', 'libffi.so.7'}:
        raise ValueError(f'Unexpected GObject libffi dependency: {sorted(ffi)}')
    candidate_ffi = ffi.pop()
    if candidate_ffi == 'libffi.so.6':
        replacement.pop('libffi.so.7', None)
    work = Path(tempfile.mkdtemp(prefix='smoke-r150.', dir=build))
    stage = work / 'lib'
    stage.mkdir()
    for soname, path in replacement.items():
        (stage / soname).symlink_to(path.resolve(strict=True))
    cache = work / 'font-cache'
    cache.mkdir()
    font_config = work / 'fonts.conf'
    font_config.write_text(
        '<?xml version="1.0"?><fontconfig>'
        f'<dir>{escape(str(root / "usr/share/fonts"))}</dir>'
        f'<cachedir>{escape(str(cache))}</cachedir></fontconfig>\n', encoding='utf-8')
    env = dict(PATH='/usr/bin:/bin', HOME=str(work), XDG_CACHE_HOME=str(cache),
               LC_ALL='C.UTF-8', FONTCONFIG_FILE=str(font_config))
    results = {}
    print(f'Reports: {work}', flush=True)

    def run(name, cmd, timeout=40):
        try:
            proc = subprocess.run(list(map(str, cmd)), cwd=work, env=env, timeout=timeout,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            data, rc = proc.stdout, proc.returncode
        except subprocess.TimeoutExpired as exc:
            data, rc = exc.stdout or b'', 124
        (work / f'{name}.log').write_bytes(data)
        output = data.decode('utf-8', errors='replace')
        results[name] = {'exit': rc}
        return rc, output

    def report(name, ok, message):
        results[name].update(ok=ok, detail=message)
        print(f'{"PASS" if ok else "FAIL"} {name}: {message}', flush=True)

    def guest(variant, *args, list_only=False, cpu='cortex-a76', trace=False):
        paths = [root / 'lib64', base, root / 'lib', root / 'usr/lib']
        if variant == 'candidate':
            paths.insert(0, stage)
        prefix = ['qemu-aarch64', '-cpu', cpu, '-L', root]
        if trace:
            prefix.append('-strace')
        prefix += ['-E', 'LD_BIND_NOW=1']
        loader = [root / 'lib64/ld-linux-aarch64.so.1', '--inhibit-cache',
                  '--library-path', ':'.join(map(str, paths))]
        if list_only:
            prefix += ['-E', 'LD_TRACE_LOADED_OBJECTS=1', '-E', 'LD_WARN=yes']
        return prefix + loader + list(args)

    def check_maps(variant, program, required):
        name = f'{variant}-map-{program.name}'
        rc, output = run(name, guest(variant, program, list_only=True))
        mapped = dict(re.findall(r'^\s*(\S+)\s*=>\s*(/[^\n]+?)\s+\(0x[\da-fA-F]+\)', output, re.M))
        expected = {}
        for lib in required:
            parent = stage if variant == 'candidate' and lib in replacement else base
            expected[lib] = (parent / lib).resolve()
        mismatches = [lib for lib, path in expected.items()
                      if lib not in mapped or Path(mapped[lib]).resolve() != path]
        external = [path for path in mapped.values()
                    if not Path(path).resolve().is_relative_to(root)
                    and Path(path).resolve() not in replacement_paths]
        both_ffi = 'libffi.so.6' in mapped and 'libffi.so.7' in mapped
        error = re.search(r'not found|undefined symbol|cannot open|cannot load', output, re.I)
        ok = rc == 0 and not mismatches and not external and not error and not both_ffi
        report(name, ok, f'exit={rc}, wrong or missing={mismatches}, external={external}, both FFI SONAMEs={both_ffi}' + (f', {error.group()}' if error else ''))
        return ok

    binary = work / 're2-gobject-smoke'
    source = Path(__file__).resolve().with_name('elish_r150_smoke.cc')
    flags = ['clang++', '--target=aarch64-linux-gnu', '-march=armv8.2-a', '-stdlib=libc++',
             '-isystem', '/usr/lib/llvm-19/include/c++/v1', '-std=c++17', '-O2',
             '-DABSL_CONSUME_DLL', '-fno-exceptions', '-nostdlib++', '-fuse-ld=lld']
    for path in (glib, glib / 'glib', glib_build, glib_build / 'glib', glib_build / 'gobject',
                 port / 'third_party_fetch/re2_r150', port / 'abseil-cpp'):
        flags += ['-I', path]
    reference_libs = [base / name for name in ('libre2.so.11', 'libgobject-2.0.so.0', 'libglib-2.0.so.0',
                                               'libabseil_dll.so.2401.0.0', 'libc++.so.1', 'libc++abi.so.1', 'libgcc_s.so.1')]
    rc, output = run('compile', [*flags, source, '-o', binary,
                                '-Wl,--as-needed,-z,defs,-z,now,--allow-shlib-undefined',
                                f'-Wl,-rpath-link,{base}:{root / "lib64"}',
                                *reference_libs, '-pthread'], timeout=90)
    report('compile', rc == 0, 'compiled against reference headers and library SONAMEs' if rc == 0 else output.strip())
    replacement_paths = {path.resolve() for path in replacement.values()}

    def explain_illegal(name, rc, output, variant, make_args):
        if rc not in (-4, 132) and 'Illegal instruction' not in output:
            return
        diagnostic = f'{name}-sigill'
        trace_rc, trace = run(diagnostic, guest(variant, *make_args(diagnostic), trace=True))
        fault = fault_location(trace)
        results[diagnostic]['fault'] = fault
        report(diagnostic, bool(fault.get('elf_vaddr')), f'exit={trace_rc}, {fault}')
        control = f'{name}-max'
        control_rc, control_output = run(control, guest(variant, *make_args(control), cpu='max'))
        report(control, control_rc == 0, control_output.strip() or f'exit={control_rc}')

    for variant in ('original', 'candidate'):
        check_maps(variant, root / 'usr/bin/process_killer', ('libbase-core.so', 'libre2.so.11'))
        ffi_soname = candidate_ffi if variant == 'candidate' else 'libffi.so.6'
        if rc == 0 and check_maps(variant, binary, ('libre2.so.11', 'libgobject-2.0.so.0', ffi_soname)):
            for case in ('re2', 'gobject'):
                name = f'{variant}-{case}'
                run_rc, out = run(name, guest(variant, binary, case))
                report(name, run_rc == 0 and bool(out.strip()), out.strip() or f'exit={run_rc}')
                explain_illegal(name, run_rc, out, variant, lambda _: (binary, case))
        render_libs = ('libgobject-2.0.so.0', 'libfontconfig.so.1', 'libcairo.so.2', 'libharfbuzz.so.0', ffi_soname)
        if check_maps(variant, root / 'usr/bin/pango-view', render_libs):
            name = f'{variant}-pango'
            image = work / f'{name}.png'

            def pango_args(test):
                return (root / 'usr/bin/pango-view', '--backend=cairo', '--no-display',
                        '--font=Noto Sans 18', '--text=Elish R150', f'--output={work / (test + ".png")}')

            render_rc, out = run(name, guest(variant, *pango_args(name)))
            try:
                if render_rc != 0:
                    raise ValueError(out.strip() or f'exit={render_rc}')
                width, height = png_size(image)
                report(name, True, f'rendered {width}x{height} PNG')
            except (ValueError, OSError, struct.error, zlib.error) as exc:
                report(name, False, str(exc))
                explain_illegal(name, render_rc, out, variant, pango_args)

    original_png, candidate_png = [work / f'{name}-pango.png' for name in ('original', 'candidate')]
    if all(results.get(f'{name}-pango', {}).get('ok') for name in ('original', 'candidate')):
        identical = original_png.read_bytes() == candidate_png.read_bytes()
        print(f'PNG bytes identical: {identical}', flush=True)
    elif results.get('original-pango-max', {}).get('ok') and results.get('candidate-pango', {}).get('ok'):
        control = work / 'original-pango-max.png'
        try:
            dimensions = png_size(control)
            identical = control.read_bytes() == candidate_png.read_bytes()
            results['candidate-pango']['max_control_identical'] = identical
            print(f'Original max CPU reference: {dimensions[0]}x{dimensions[1]}, PNG bytes identical: {identical}', flush=True)
        except (ValueError, OSError, struct.error, zlib.error) as exc:
            print(f'Original max CPU reference unsuitable for byte comparison: {exc}', flush=True)
    (work / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')
    required = ('candidate-map-process_killer', 'candidate-re2', 'candidate-gobject', 'candidate-pango')
    return 0 if all(results.get(name, {}).get('ok') for name in required) else 1


if __name__ == '__main__':
    raise SystemExit(main())
