import collections
import json
import re
import subprocess
import sys
from pathlib import Path


BASELINE = b'-march=armv8.2-a+norcpc'
COMPILER = b'../../third_party/llvm-build/Release+Asserts/bin/clang'
TRIPLE = b'--target=aarch64-cros-linux-gnu'
SPECIAL = {
    'crc32c': ('armv8-a',),
    'libaom': ('armv8-a+crc', 'armv8.2-a+dotprod', 'armv8.2-a+dotprod+i8mm',
               'armv8.2-a+dotprod+i8mm+sve', 'armv9-a+i8mm+sve2+norcpc'),
    'libvpx': ('armv8.2-a+dotprod', 'armv8.2-a+i8mm', 'armv8.2-a+dotprod+i8mm+sve', 'armv9-a+sve2+norcpc'),
    'libyuv': ('armv8-a+dotprod+i8mm', 'armv9-a+i8mm+sve2+norcpc'),
    'xnnpack': ('armv8.2-a+bf16', 'armv8.2-a+dotprod', 'armv8.2-a+dotprod+fp16', 'armv8.2-a+fp16',
                'armv8.2-a+fp16+dotprod', 'armv8.2-a+i8mm+fp16', 'armv8.2-a+sve+sve2'),
}
SOURCE = re.compile(rb"(?:^|\s)-c\s+'?([^'\s]+)'?")
OUTPUT = re.compile(rb"(?:^|\s)-o\s+'?([^'\s]+)'?\s*$")
ARCH = re.compile(rb'(?<!\S)-march=\S+')
CPU = re.compile(rb'(?<!\S)-mcpu=\S+')
RCPC = re.compile(r'(?m)^\s*(?:ldapr\w*|ldapur\w*|stlur\w*)\s')


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def graph(ninja, out):
    counts = collections.Counter()
    by_ext = collections.Counter()
    examples = {}
    total = 0
    process = subprocess.Popen([ninja, '-C', out, '-t', 'commands', 'chrome'], stdout=subprocess.PIPE)
    with process:
        try:
            for line in process.stdout:
                if TRIPLE not in line or b' -c ' not in line or not line.lstrip().startswith(COMPILER):
                    continue
                match = SOURCE.search(line)
                require(match is not None, 'Missing source argument in ARM64 compile command')
                source = match[1].decode('utf-8', 'surrogateescape').removeprefix('../../')
                parts = Path(source).parts
                library = parts[1] if parts[:1] == ('third_party',) else ''
                choices = ARCH.findall(line)
                require(choices[:1] == [BASELINE] and CPU.findall(line) == [b'-mcpu=generic'],
                        f'Invalid ARM64 baseline: {source}: {choices}')
                require(not re.search(rb'(?<!\S)\+rcpc(?:[23]|-immo)?(?=\s|$)', line), f'Explicit RCpc feature: {source}')
                if choices != [BASELINE]:
                    arch = choices[-1].decode('ascii').removeprefix('-march=')
                    require(len(choices) == 2 and arch in SPECIAL.get(library, ()),
                            f'Unexpected architecture override: {source}: {choices}')
                    target = OUTPUT.search(line)
                    require(target is not None and target[1].startswith(f'obj/third_party/{library}/'.encode()),
                            f'Unexpected object for specialized target: {source}')
                    key = (library, arch)
                    counts[key] += 1
                    examples.setdefault(key, target[1].decode('ascii'))
                total += 1
                by_ext[Path(source).suffix] += 1
            require(process.wait() == 0, 'Bundled Ninja failed to expand the chrome graph')
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait()
    require(total >= 50_000, f'Only {total} ARM64 compiler commands identified')
    expected = {(lib, arch) for lib, arches in SPECIAL.items() for arch in arches}
    require(counts.keys() == expected, f'No build commands for expected ISA groups: {expected - counts.keys()}')
    return total, by_ext, counts, examples


def instruction_check(clang, arch):
    common = [clang, TRIPLE.decode(), '-mcpu=generic', '-march=' + arch]
    load = 'int load(const int *p) { return __atomic_load_n(p, __ATOMIC_ACQUIRE); }\n'
    asm = subprocess.check_output([*common, '-O2', '-S', '-x', 'c', '-', '-o', '-'], input=load, text=True, timeout=30)
    require(re.search(r'(?m)^\s*ldar\s', asm) and not RCPC.search(asm), f'RCpc encountered with {arch}')
    compile_instruction = [*common, '-x', 'assembler', '-c', '-', '-o', '/dev/null']
    subprocess.run(compile_instruction, input='ret\n', text=True, check=True, timeout=30)
    for instruction in ('ldapr w0, [x1]', 'ldapur w0, [x1, #1]', 'stlur w0, [x1, #1]'):
        result = subprocess.run(compile_instruction, input=instruction+'\n', text=True, capture_output=True, timeout=30)
        require(result.returncode != 0 and 'instruction requires: rcpc' in result.stderr,
                f'{arch} did not reject {instruction}: {result.stderr.strip()}')


def main():
    if len(sys.argv) != 5:
        raise SystemExit('Expected Ninja executable, Clang executable, output directory and report path')
    ninja, clang, out, report = map(Path, sys.argv[1:])
    args = (out/'args.gn').read_text()
    for name, value in {'target_cpu': '"arm64"', 'target_os': '"chromeos"', 'is_chromeos_device': 'true',
                        'cros_arm64_arch_as_default': 'true', 'cros_target_cpu_arch': '"armv8.2-a+norcpc"',
                        'use_thin_lto': 'false', 'use_remoteexec': 'false'}.items():
        require(re.search(rf'(?m)^{name}\s*=\s*{re.escape(value)}\s*$', args), f'Invalid GN setting: {name}')
    total, by_ext, counts, examples = graph(ninja, out)
    arches = sorted({BASELINE.decode().removeprefix('-march='), *(key[1] for key in counts)})
    for arch in arches:
        instruction_check(clang, arch)
    selected = [{'library': lib, 'arch': arch, 'count': counts[lib, arch], 'object': examples[lib, arch]}
                for lib, arch in sorted(counts)]
    data = {'baseline': 'armv8.2-a+norcpc', 'arm64_compiler_commands': total, 'source_suffixes': dict(by_ext),
            'rcpc_rejection_tested': arches, 'specialized': selected}
    report.write_text(json.dumps(data, indent=2)+'\n')
    print(f'{total} ARM64 compiler commands verified, {sum(counts.values())} specialized commands in {len(counts)} groups; '
          f'RCpc/RCpc2 rejected for all {len(arches)} architecture choices', flush=True)


if __name__ == '__main__':
    main()
