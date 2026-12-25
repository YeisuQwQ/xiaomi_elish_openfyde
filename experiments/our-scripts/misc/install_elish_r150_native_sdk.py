import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path


E_SDK = Path('/mnt/elish-r150-build/r150/sdk')
D_BUILD = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build')
D_SDK = D_BUILD / 'sdk'
ARCHIVES = {'environment': ('sdk-environment.tar.xz', 49536),
            'toolchain': ('sdk-arm64-toolchain.tar.xz', 739010592),
            'sysroot': ('sdk-sysroot.tar.xz', 909816728)}
PUBLIC_BUILD = 'https://storage.googleapis.com/chromiumos-image-archive/arm64-generic-public/R150-16700.56.0'
URLS = {'environment': PUBLIC_BUILD + '/environment_chromeos-base_chromeos-chrome.tar.xz',
        'toolchain': 'https://storage.googleapis.com/chromiumos-sdk/2026/05/aarch64-cros-linux-gnu-2026.05.31.85132.tar.xz',
        'sysroot': PUBLIC_BUILD + '/sysroot_chromeos-base_chromeos-chrome.tar.xz'}
E_UUID = '8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2'
D_UUID = '5f6064ee-d6fe-43ed-8441-fba4a8476204'
GIB = 1024**3


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def uuid(path):
    return subprocess.check_output(['findmnt', '-n', '-o', 'UUID', '-T', str(path)], text=True).strip()


def regular(path):
    require(path.resolve(strict=True) == path and stat.S_ISREG(path.lstat().st_mode), path)
    return path


def digest(path):
    with regular(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def host_free():
    fs = os.statvfs('/mnt/d')
    return fs.f_bavail * fs.f_frsize


def guarded(args, **kwargs):
    with subprocess.Popen(args, **kwargs) as process:
        try:
            while True:
                try:
                    code = process.wait(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    require(host_free() >= 12 * GIB, 'D fell below the 12 GiB host reserve')
            require(code == 0, f'{args[0]} exited with {code}')
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def smoke(work):
    sysroot = work / 'extracted/sysroot'
    cc = work / 'extracted/toolchain/usr/bin/aarch64-cros-linux-gnu-clang++'
    require(cc.is_file() and cc.resolve().is_relative_to(work) and
            (sysroot / 'usr/share/libchrome/BASE_VER').read_text().strip() == '1637537', 'Wrong SDK layout or BASE_VER')
    probe = work / 'native-probe'
    probe.mkdir()
    cpp = probe / 'probe.cc'
    cpp.write_text('#include <atomic>\n#include <cstdio>\n'
                   'static __attribute__((noinline)) int load(const std::atomic<int>& n) {return n.load(std::memory_order_acquire);}\n'
                   'int main() {std::atomic<int> n{870}; int v=load(n); std::printf("elish R150 SDK: %d\\n",v); return v!=870;}\n')
    flags = [cc, '--sysroot=' + str(sysroot), '-stdlib=libc++', '-O2', '-mcpu=generic', '-march=armv8.2-a+norcpc']
    subprocess.run([*flags, '-S', cpp, '-o', probe/'probe.s'], check=True, timeout=60)
    instructions = [line.split()[0] for line in (probe/'probe.s').read_text().splitlines() if line.strip()]
    require('ldar' in instructions and not any(i.startswith(('ldapr', 'ldapur', 'stlur')) for i in instructions),
            'Unexpected ARM64 instructions')
    executable = probe / 'probe'
    subprocess.run([*flags, '-fuse-ld=lld', '-Wl,-z,now,-z,relro', cpp, '-o', executable], check=True, timeout=60)
    output = subprocess.check_output(['qemu-aarch64', '-cpu', 'cortex-a76', '-L', sysroot,
                                      sysroot/'lib64/ld-linux-aarch64.so.1', '--inhibit-cache', '--library-path',
                                      f'{sysroot}/lib64:{sysroot}/usr/lib64', executable], text=True, timeout=30,
                                     env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
    require(output.strip() == 'elish R150 SDK: 870', output)
    (probe/'runtime.log').write_text(output)
    print(output.strip(), flush=True)


def main():
    require(E_SDK.resolve(strict=True) == E_SDK and uuid(E_SDK) == E_UUID, 'E build volume is unavailable')
    require(D_BUILD.parent.resolve(strict=True) == D_BUILD.parent and uuid(D_BUILD.parent) == D_UUID,
            'Native Debian volume was not verified')
    require(not D_SDK.exists() and not D_SDK.is_symlink(), f'Native SDK already exists: {D_SDK}')
    require(host_free() >= 18 * GIB, 'D needs 18 GiB free before SDK transfer')
    D_BUILD.mkdir(exist_ok=True)
    require(D_BUILD.resolve(strict=True) == D_BUILD and uuid(D_BUILD) == D_UUID, 'Wrong staging volume')
    work = Path(tempfile.mkdtemp(prefix='sdk-copy.', dir=D_BUILD))
    print('Native Debian SDK staging:', work, flush=True)
    sums = {}
    for line in regular(E_SDK/'SDK-SHA256SUMS').read_text().splitlines():
        value, name = line.split(maxsplit=1)
        source = Path(name)
        require(source.parent == E_SDK/'archives' and len(value) == 64 and source.name not in sums, line)
        sums[source.name] = value
    require(sums.keys() == {filename for filename, _ in ARCHIVES.values()}, 'Unexpected SDK archive receipt')
    extracted = work / 'extracted'
    extracted.mkdir()
    for variant, (name, length) in ARCHIVES.items():
        upstream = regular(E_SDK/'archives'/name)
        require(upstream.stat().st_size == length, f'SDK receipt has an unexpected size: {name}')
        archive = work / name
        guarded(['curl', '--fail', '--location', '--retry', '2', '--retry-delay', '2', '--connect-timeout', '15',
                 '--speed-limit', '1024', '--speed-time', '60', '--max-time', '900', '--no-progress-meter',
                 '--max-filesize', str(length), '--output', str(archive), URLS[variant]])
        require(archive.stat().st_size == length and digest(archive) == sums[name], f'SDK archive changed: {name}')
        out = extracted / variant
        out.mkdir()
        require(host_free() >= 12 * GIB, 'D host reserve is too low')
        guarded(['tar', '-xJf', str(archive), '--no-same-owner', '--no-same-permissions', '-C', str(out)])
        regular(archive).unlink()
        print('Verified and extracted on native D:', variant, flush=True)
    for name in ('release-manifest.xml', 'public-build-report.json'):
        shutil.copyfile(regular(E_SDK/name), work/name)
    smoke(work)
    (work/'NATIVE-SDK-VERIFIED.json').write_text(json.dumps({'sdk': '2026.05.31.85132', 'version': 'R150-16700.56.0',
        'filesystem_uuid': D_UUID, 'base_ver': 1637537, 'archives': sums, 'cortex_a76': 'pass'}, indent=2) + '\n')
    require(not D_SDK.exists() and not D_SDK.is_symlink(), f'Native SDK destination changed: {D_SDK}')
    work.rename(D_SDK)
    print('Native SDK ready:', D_SDK, f'Windows D available: {host_free()/GIB:.2f} GiB', flush=True)


if __name__ == '__main__':
    main()
