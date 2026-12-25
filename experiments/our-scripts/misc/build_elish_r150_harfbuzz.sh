set -euo pipefail

port=/home/yeisu/chromaos-port
build="$port/platform2-build-r150"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
prior="$build/cairo-r150.BYkZSDIW/stage"
font="$build/fontconfig-r150.YphMBmtp"
glib="$port/glib-2.76.4"
archive=harfbuzz-8.5.0.tar.xz
checksum=d5762f77b0913792d34596e6f3adb98ab693e2ef928396f997ca2e647ca7cad13fdd204fa15b49e2f7c33320ff210d7f078215d5765c9365571458b919a4f10c
test -s "$prior/libcairo.so.2"
test -s "$prior/libgobject-2.0.so.0"
test -s "$font/freetype-2.13.3/include/ft2build.h"
test -s "$glib/build/glib/glibconfig.h"
work=$(mktemp -d "$build/harfbuzz-r150.XXXXXXXX")
cd "$work"
printf 'Build directory: %s\n' "$work"

verified=false
for url in "https://github.com/harfbuzz/harfbuzz/releases/download/8.5.0/$archive" \
           "https://storage.googleapis.com/chromeos-localmirror/distfiles/$archive" \
           "https://sources.buildroot.net/harfbuzz/$archive"; do
    if curl -fsSL --max-time 60 "$url" -o "$archive" && printf '%s  %s\n' "$checksum" "$archive" | sha512sum -c -; then
        verified=true
        break
    fi
done
test "$verified" = true
tar -xf "$archive"

mkdir pkgconfig target-lib stage
cp "$prior"/lib*.so* stage/
for lib in "freetype:libfreetype.so.6" "glib-2.0:libglib-2.0.so.0"; do
    test -r "$root/usr/lib64/${lib#*:}"
    ln -s "$root/usr/lib64/${lib#*:}" "target-lib/lib${lib%%:*}.so"
done
printf 'Name: FreeType\nDescription: Target FreeType ABI\nVersion: 26.2.20\nLibs: -L%s/target-lib -lfreetype\nCflags: -I%s/freetype-2.13.3/include\n' "$work" "$font" > pkgconfig/freetype2.pc
printf 'Name: GLib\nDescription: Target GLib ABI\nVersion: 2.76.4\nLibs: -L%s/target-lib -lglib-2.0\nCflags: -I%s -I%s/glib -I%s/build -I%s/build/glib\n' "$work" "$glib" "$glib" "$glib" "$glib" > pkgconfig/glib-2.0.pc

printf '%s\n' '[binaries]' "c = ['clang', '--target=aarch64-linux-gnu']" "cpp = ['clang++', '--target=aarch64-linux-gnu']" \
    "ar = 'llvm-ar'" "strip = 'llvm-strip'" "pkg-config = '/usr/bin/pkg-config'" \
    '[host_machine]' "system = 'linux'" "cpu_family = 'aarch64'" "cpu = 'armv8.2-a'" "endian = 'little'" \
    '[properties]' 'needs_exe_wrapper = true' "pkg_config_libdir = '$work/pkgconfig'" \
    '[built-in options]' "c_args = ['-march=armv8.2-a', '-fstack-protector-strong']" \
    "cpp_args = ['-march=armv8.2-a', '-fstack-protector-strong', '-stdlib=libc++', '-isystem', '/usr/lib/llvm-19/include/c++/v1']" \
    "c_link_args = ['-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" \
    "cpp_link_args = ['-nostdlib++', '-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" > cross.ini

unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR
python3 - <<'PY' > meson-flags
import re
from pathlib import Path

src = Path('harfbuzz-8.5.0')
option_file = next(p for p in (src / 'meson.options', src / 'meson_options.txt') if p.is_file())
parts = re.split(r"\boption\s*\(\s*['\"]([\w-]+)['\"]\s*,", option_file.read_text())
options = dict(zip(parts[1::2], parts[2::2]))
assert {'glib', 'freetype'} <= options.keys()
for name in ('glib', 'freetype', 'tests', 'utilities', 'introspection', 'docs', 'benchmark'):
    if name in options:
        kind = re.search(r"\btype\s*:\s*['\"](feature|boolean)['\"]", options[name])
        if kind is not None:
            on = name in ('glib', 'freetype')
            value = ('enabled' if on else 'disabled') if kind[1] == 'feature' else ('true' if on else 'false')
            print(f'-D{name}={value}')
PY
mapfile -t flags < meson-flags
if ! meson setup output harfbuzz-8.5.0 --cross-file cross.ini --prefix /usr --libdir lib64 \
    -Doptimization=2 -Ddebug=false --wrap-mode=nofallback -Dauto_features=disabled "${flags[@]}" > configure.log 2>&1; then
    printf 'Meson failed; see %s/configure.log\n' "$work" >&2
    exit 1
fi
if ! ninja -C output -j8 src/libharfbuzz.so.0.60850.0 > build.log 2>&1; then
    printf 'Ninja failed; see %s/build.log\n' "$work" >&2
    exit 1
fi

llvm-strip -o stage/libharfbuzz.so.0 output/src/libharfbuzz.so.0.60850.0
patchelf --remove-rpath stage/libharfbuzz.so.0
python3 - "$root" "$work/stage" <<'PY'
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile


def describe(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        assert elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN', path
        tags = list(elf.get_section_by_name('.dynamic').iter_tags())
        exports = {sym.name for sym in elf.get_section_by_name('.dynsym').iter_symbols()
                   if sym.name and sym['st_shndx'] != 'SHN_UNDEF'
                   and sym['st_info']['bind'] in ('STB_GLOBAL', 'STB_WEAK', 'STB_LOOS')
                   and sym['st_other']['visibility'] in ('STV_DEFAULT', 'STV_PROTECTED')}
        return ({t.soname for t in tags if t.entry.d_tag == 'DT_SONAME'},
                {t.needed for t in tags if t.entry.d_tag == 'DT_NEEDED'},
                {t.entry.d_tag for t in tags if t.entry.d_tag in ('DT_RPATH', 'DT_RUNPATH')}, exports)


root, stage = map(Path, sys.argv[1:])
summary = {}
for lib in sorted(stage.iterdir()):
    names, deps, paths, exports = describe(lib)
    assert names == {lib.name} and not paths, (lib, names, paths)
    assert all('/' not in dep and any((p / dep).is_file() for p in (stage, root / 'usr/lib64', root / 'lib64'))
               for dep in deps), (lib, deps)
    old = root / 'usr/lib64' / lib.name
    _, old_deps, _, old_exports = describe(old) if old.is_file() else (set(), set(), set(), set())
    missing = old_exports - exports
    vals = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', str(lib)], text=True)
    hits = re.findall(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|xpaci|xpacd)\w*\b.*', vals, flags=re.M)
    assert not hits, (lib, hits[:4])
    if lib.name in ('libfontconfig.so.1', 'libcairo.so.2', 'libharfbuzz.so.0'):
        assert deps == old_deps, (lib, sorted(old_deps), sorted(deps))
        limit = {'__udivti3', '__udivmodti4'} if lib.name == 'libcairo.so.2' else set()
        assert missing <= limit, (lib, sorted(missing))
    summary[lib.name] = {'needed': sorted(deps), 'added_needed': sorted(deps - old_deps),
                         'missing_reference_exports': sorted(missing), 'bytes': lib.stat().st_size,
                         'sha256': hashlib.sha256(lib.read_bytes()).hexdigest()}
    print(f'{lib.name}: {len(missing)} missing reference exports; {len(hits)} flagged instructions')
(stage.parent / 'stage-elf.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
PY

printf 'Runtime staging directory: %s/stage\n' "$work"
python3 /mnt/e/AI2/tmp/run_elish_r150_smoke.py --library-dir "$work/stage"
