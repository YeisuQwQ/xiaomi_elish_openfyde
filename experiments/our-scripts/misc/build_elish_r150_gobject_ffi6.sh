set -euo pipefail

port=/home/yeisu/chromaos-port
project="$port/platform2-build-r150"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
glib="$port/glib-2.76.4"
prior="$project/harfbuzz-r150.YMTT4MAx/stage"
source_archive=libffi-3.1.tar.gz
archive_hash=97feeeadca5e21870fa4433bc953d1b3af3f698d5df8a428f68b73cd60aef6eb
tools=$(dirname "$(realpath "$0")")
test -s "$prior/libharfbuzz.so.0"
test -s "$root/usr/lib64/libffi.so.6"
test -s "$glib/meson.build"
work=$(mktemp -d "$project/gobject-ffi6-r150.XXXXXXXX")
printf 'Build directory: %s\n' "$work"
cd "$work"

verified=false
for url in "https://sourceware.org/pub/libffi/$source_archive" \
           "https://storage.googleapis.com/chromeos-localmirror/distfiles/$source_archive" \
           "https://sources.buildroot.net/libffi/$source_archive"; do
    if curl -fsSL --max-time 30 "$url" -o "$source_archive" && printf '%s  %s\n' "$archive_hash" "$source_archive" | sha256sum -c -; then
        verified=true
        break
    fi
done
test "$verified" = true
tar -xf "$source_archive"
mkdir ffi-headers pkgconfig target-lib stage
(
    cd ffi-headers
    CC=aarch64-linux-gnu-gcc "$work/libffi-3.1/configure" --build=x86_64-linux-gnu --host=aarch64-linux-gnu > configure.log 2>&1
) || { tail -30 ffi-headers/configure.log >&2; exit 1; }
test -s ffi-headers/include/ffi.h
test -s ffi-headers/include/ffitarget.h
ln -s "$root/usr/lib64/libffi.so.6" target-lib/libffi.so
printf 'Name: libffi\nDescription: Target libffi 3.1 ABI\nVersion: 3.1\nLibs: -L%s/target-lib -lffi\nCflags: -I%s/ffi-headers/include\n' "$work" "$work" > pkgconfig/libffi.pc
cp "$port/aarch64-pkgconfig/libpcre2-8.pc" pkgconfig/

printf '%s\n' '[binaries]' "c = ['clang', '--target=aarch64-linux-gnu']" "cpp = ['clang++', '--target=aarch64-linux-gnu']" \
    "ar = 'llvm-ar'" "strip = 'llvm-strip'" "pkg-config = '/usr/bin/pkg-config'" \
    '[host_machine]' "system = 'linux'" "cpu_family = 'aarch64'" "cpu = 'armv8.2-a'" "endian = 'little'" \
    '[properties]' 'needs_exe_wrapper = true' "pkg_config_libdir = '$work/pkgconfig'" \
    '[built-in options]' "c_args = ['-march=armv8.2-a', '-fstack-protector-strong']" \
    "cpp_args = ['-march=armv8.2-a']" \
    "c_link_args = ['-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" \
    "cpp_link_args = ['-nostdlib++', '-fuse-ld=lld']" > cross.ini

unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR LD_LIBRARY_PATH LD_PRELOAD
if ! meson setup output "$glib" --cross-file cross.ini --prefix /usr --libdir lib64 \
    -Doptimization=2 -Ddebug=false --wrap-mode=nodownload -Ddefault_library=shared \
    -Dlibmount=disabled -Dselinux=disabled -Dxattr=false -Dtests=false -Dinstalled_tests=false \
    -Dnls=disabled -Dsysprof=disabled > configure.log 2>&1; then
    tail -45 configure.log >&2
    exit 1
fi
if ! ninja -C output -j8 gobject/libgobject-2.0.so.0.7600.4 > build.log 2>&1; then
    tail -55 build.log >&2
    exit 1
fi

for soname in libbase-core.so libcairo.so.2 libfontconfig.so.1 libharfbuzz.so.0 libre2.so.11; do
    cp "$prior/$soname" stage/
done
llvm-strip -o stage/libgobject-2.0.so.0 output/gobject/libgobject-2.0.so.0.7600.4
patchelf --remove-rpath stage/libgobject-2.0.so.0
python3 - "$root/usr/lib64/libgobject-2.0.so.0" "$work/stage/libgobject-2.0.so.0" <<'PY'
import re
import subprocess
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile


def describe(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        assert elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN', path
        needed, sonames, paths = set(), set(), set()
        for tag in elf.get_section_by_name('.dynamic').iter_tags():
            kind = tag.entry.d_tag
            if kind == 'DT_NEEDED':
                needed.add(tag.needed)
            elif kind == 'DT_SONAME':
                sonames.add(tag.soname)
            elif kind in ('DT_RPATH', 'DT_RUNPATH'):
                paths.add(kind)
        exports = {sym.name: (sym['st_info']['type'], sym['st_size'] if sym['st_info']['type'] in ('STT_TLS', 'STT_OBJECT') else None)
                   for sym in elf.get_section_by_name('.dynsym').iter_symbols()
                   if sym.name and sym['st_shndx'] != 'SHN_UNDEF'
                   and sym['st_info']['bind'] in ('STB_GLOBAL', 'STB_WEAK', 'STB_LOOS')
                   and sym['st_other']['visibility'] in ('STV_DEFAULT', 'STV_PROTECTED')}
        return needed, sonames, paths, exports


original, candidate = map(Path, sys.argv[1:])
old_needed, _, _, old_exports = describe(original)
needed, sonames, paths, exports = describe(candidate)
assert sonames == {'libgobject-2.0.so.0'} and not paths, (sonames, paths)
assert 'libffi.so.6' in needed and 'libffi.so.7' not in needed, needed
assert not needed - old_needed, (old_needed, needed)
changed = {name for name, shape in old_exports.items() if exports.get(name) != shape}
assert not changed, sorted(changed)
asm = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', str(candidate)], text=True)
hits = re.findall(r'^\s*[\da-f]+:\s+(?:ldapur|stlur|xpaci|xpacd)\w*\b.*', asm, flags=re.M)
assert not hits, hits[:10]
print(f'GObject: {len(old_exports)} original public ELF symbols retained; DT_NEEDED={sorted(needed)}')
PY
sha256sum stage/*.so*
printf 'Runtime staging directory: %s/stage\n' "$work"
python3 "$tools/run_elish_r150_smoke.py" --library-dir "$work/stage"
