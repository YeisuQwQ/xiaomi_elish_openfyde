set -euo pipefail

port=/home/yeisu/chromaos-port
lab="$port/platform2-build-r150/stateful-lab"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
verify_only=false
if [[ ${1:-} == --verify-only ]]; then
    verify_only=true
    shift
    (($# == 1))
fi
(( $# <= 1 ))
src_version=3.2.1
archive="openssl-$src_version.tar.gz"
sha=bab2b2419319f1feffaba4692f03edbf13b44d1090c6e075a2d69dad67a2d51e64e6edbf83456a26c83900a726d20d2c4ee4ead9c94b322fd0b536f3b5a863c4
gentoo=https://chromium.googlesource.com/chromiumos/overlays/portage-stable/+/f11b54da1eb3f0a18eec88d7ecf729ec8556372f/dev-libs/openssl/files
cros=https://chromium.googlesource.com/chromiumos/overlays/chromiumos-overlay/+/9177b46f65284774e9a6b32247764d14a8836343/dev-libs/openssl/files
if (($# == 0)); then
    work=$(mktemp -d "$lab/openssl-lab.XXXXXXXX")
else
    work=$(realpath -e -- "$1")
    [[ "$(dirname -- "$work")" == "$lab" && "$work" == "$lab/openssl-lab."* ]]
fi
printf 'OpenSSL lab directory: %s\n' "$work"
cd "$work"
src="$work/openssl-$src_version"
if ! "$verify_only"; then
if [[ ! -e "$archive" ]]; then
    for url in "https://github.com/openssl/openssl/releases/download/openssl-$src_version/$archive" \
        "https://www.openssl.org/source/old/3.2/$archive" \
        "https://storage.googleapis.com/chromeos-localmirror/distfiles/$archive"; do
        if curl -fsSL --max-time 55 "$url" -o "$archive" && printf '%s  %s\n' "$sha" "$archive" | sha512sum -c -; then
            break
        fi
    done
fi
printf '%s  %s\n' "$sha" "$archive" | sha512sum -c -
if [[ ! -d "openssl-$src_version" ]]; then
    tar -xf "$archive"
fi
mkdir -p patches stage
for item in "$gentoo/openssl-3.2.1-p11-segfault.patch" "$cros/openssl-1.1.1j-blocklist.patch"; do
    file="$work/patches/${item##*/}"
    if [[ ! -s "$file" ]]; then
        curl -fsSL --max-time 20 "$item?format=TEXT" | base64 -d > "$file"
    fi
    if ! git -C "$src" apply -C1 --reverse --check "$file" >/dev/null 2>&1; then
        git -C "$src" apply -C1 --check "$file"
        git -C "$src" apply -C1 "$file"
    fi
    git -C "$src" apply -C1 --reverse --check "$file"
done

mkdir -p "$work/headers"
if [[ ! -r "$work/headers/usr/include/brotli/decode.h" ]]; then
    apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=20 download libbrotli-dev
    packages=(libbrotli-dev_*.deb)
    ((${#packages[@]} == 1))
    dpkg-deb -x "${packages[0]}" "$work/headers"
fi
test -r "$work/headers/usr/include/brotli/decode.h"
test -r "$work/headers/usr/include/brotli/encode.h"
for name in zlib.h zconf.h zstd.h zstd_errors.h; do
    test -r "/usr/include/$name"
    cp "/usr/include/$name" "$work/headers/usr/include/"
done

cd "$src"
unset CROSS_COMPILE CFLAGS CPPFLAGS LDFLAGS LD_LIBRARY_PATH LD_PRELOAD OPENSSL_CONF OPENSSL_MODULES
export SOURCE_DATE_EPOCH=1
export CC='clang --target=aarch64-linux-gnu'
export AR=llvm-ar
export RANLIB=llvm-ranlib
if ! perl Configure linux-aarch64 --prefix=/usr --openssldir=/etc/ssl --libdir=lib64 shared threads no-tests \
    enable-comp enable-rc5 enable-zlib-dynamic enable-brotli-dynamic enable-zstd-dynamic \
    "-I$work/headers/usr/include" -O2 -march=armv8.2-a -fno-strict-aliasing -fstack-protector-strong -D_FILE_OFFSET_BITS=64 \
    -fuse-ld=lld -Wl,-z,now,-z,relro > "$work/configure.log" 2>&1; then
    printf 'OpenSSL configure failed; see %s/configure.log\n' "$work" >&2
    exit 1
fi
if ! make -j9 build_sw > "$work/build.log" 2>&1; then
    printf 'OpenSSL build failed; see %s/build.log\n' "$work" >&2
    exit 1
fi
for name in libcrypto.so.3 libssl.so.3; do
    llvm-strip --strip-debug -o "$work/stage/$name" "$src/$name"
done
fi
python3 - "$root" "$work/stage" "$src" <<'PY'
import re
import subprocess
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile


def get(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        assert elf.elfclass == 64 and elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN'
        tags = tuple(elf.get_section_by_name('.dynamic').iter_tags())
    syms = subprocess.check_output(['llvm-nm', '-D', '--defined-only', path], text=True)
    symbols = {fields[-1] for line in syms.splitlines() if len(fields := line.split()) == 3 and fields[1] in 'ABDIRTWV'}
    return ({t.soname for t in tags if t.entry.d_tag == 'DT_SONAME'},
            {t.needed for t in tags if t.entry.d_tag == 'DT_NEEDED'},
            {t.entry.d_tag for t in tags if t.entry.d_tag in ('DT_RPATH', 'DT_RUNPATH')}, symbols)


root, stage, source = map(Path, sys.argv[1:])
for path in (stage / 'libcrypto.so.3', stage / 'libssl.so.3'):
    base = root / 'usr/lib64' / path.name
    old, new = get(base), get(path)
    assert new[0] == old[0] == {path.name} and not new[2], new[:3]
    assert all('/' not in name and any((p / name).is_file() for p in (stage, root / 'lib64', root / 'usr/lib64'))
               for name in new[1]), (path.name, new[1])
    old_api = {name for name in old[3] if '@OPENSSL_' in name or '@@OPENSSL_' in name}
    assert old_api and old_api <= new[3], (path.name, sorted(old_api - new[3]))
    with path.open('rb') as staged_stream, (source / path.name).open('rb') as built_stream:
        staged_elf, built_elf = ELFFile(staged_stream), ELFFile(built_stream)
        for section in built_elf.iter_sections():
            if int(section['sh_flags']) & 4:
                packaged = staged_elf.get_section_by_name(section.name)
                assert packaged and packaged['sh_addr'] == section['sh_addr'] and packaged.data() == section.data(), section.name
        symtab = built_elf.get_section_by_name('.symtab')
        assert symtab and any(sym.name == '$d' or sym.name.startswith('$d.') for sym in symtab.iter_symbols()), path
    instructions = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', source / path.name], text=True)
    hits = re.findall(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|ldapr|xpaci|xpacd)\w*\b.*', instructions, re.M)
    assert not hits, (path.name, hits[:8])
    print(f'{path.name}: {len(old_api)} versioned original OpenSSL symbols retained')
PY

qemu=(qemu-aarch64 -cpu cortex-a76 -L "$root" "$root/lib64/ld-linux-aarch64.so.1" --inhibit-cache \
      --library-path "$work/stage:$root/lib64:$root/usr/lib64")
env -i PATH=/usr/bin:/bin LC_ALL=C "${qemu[@]}" "$root/usr/bin/openssl" version
printf 'abc' | env -i PATH=/usr/bin:/bin LC_ALL=C "${qemu[@]}" "$root/usr/bin/openssl" dgst -sha256 | tee "$work/digest-smoke.log"
awk '/ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad/ { ok=1 } END { exit !ok }' "$work/digest-smoke.log"
sha256sum "$work/stage/"*.so.3
printf 'Validated offline OpenSSL lab pair: %s/stage\n' "$work"
