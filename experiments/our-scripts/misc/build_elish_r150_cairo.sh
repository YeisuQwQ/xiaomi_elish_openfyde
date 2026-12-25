set -euo pipefail

port=/home/yeisu/chromaos-port
build="$port/platform2-build-r150"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
font="$build/fontconfig-r150.YphMBmtp"
overlay=https://chromium.googlesource.com/chromiumos/overlays/portage-stable/+/f11b54da1eb3f0a18eec88d7ecf729ec8556372f/x11-libs/cairo
work=$(mktemp -d "$build/cairo-r150.XXXXXXXX")
cd "$work"
printf 'Build directory: %s\n' "$work"

archive=cairo-1.18.4.tar.xz
curl -fsSL --max-time 60 "https://cairographics.org/releases/$archive" -o "$archive"
printf '%s  %s\n' 445ed8208a6e4823de1226a74ca319d3600e83f6369f99b14265006599c32ccb "$archive" | sha256sum -c -
tar -xf "$archive"
src="$work/cairo-1.18.4"
curl -fsSL --max-time 25 "$overlay/files/cairo-respect-fontconfig.patch?format=TEXT" | base64 -d > cairo-respect-fontconfig.patch
git -C "$src" apply --check "$work/cairo-respect-fontconfig.patch"
git -C "$src" apply "$work/cairo-respect-fontconfig.patch"

mkdir headers target-lib pkgconfig stage
apt-get download libpixman-1-dev libpng-dev
for deb in libpixman-1-dev_*.deb libpng-dev_*.deb; do
    dpkg-deb -x "$deb" headers
done
test -r "$work/headers/usr/include/pixman-1/pixman.h"
test -r "$work/headers/usr/include/libpng16/png.h"
test -r "$font/fontconfig-2.14.2/fontconfig/fontconfig.h"
test -r "$font/freetype-2.13.3/include/ft2build.h"
cp /usr/include/zlib.h /usr/include/zconf.h headers/usr/include/

ln -s "$root/usr/lib64/libpixman-1.so.0" target-lib/libpixman-1.so
ln -s "$root/usr/lib64/libpng16.so.16" target-lib/libpng16.so
ln -s "$root/usr/lib64/libfreetype.so.6" target-lib/libfreetype.so
ln -s "$root/usr/lib64/libz.so.1" target-lib/libz.so
llvm-strip -o stage/libfontconfig.so.1 "$build/staging-fontconfig/libfontconfig.so.1"
patchelf --remove-rpath stage/libfontconfig.so.1
ln -s "$work/stage/libfontconfig.so.1" target-lib/libfontconfig.so

emit_pc() {
    printf 'Name: %s\nDescription: Target AArch64 runtime ABI\nVersion: %s\nLibs: -L%s/target-lib -l%s\nCflags: -I%s\n' \
        "$1" "$2" "$work" "$3" "$4" > "pkgconfig/$1.pc"
}
emit_pc pixman-1 0.46.4 pixman-1 "$work/headers/usr/include/pixman-1"
emit_pc libpng 1.6.43 png16 "$work/headers/usr/include/libpng16"
cp pkgconfig/libpng.pc pkgconfig/libpng16.pc
emit_pc freetype2 26.2.20 freetype "$font/freetype-2.13.3/include"
emit_pc fontconfig 2.14.2 fontconfig "$font/fontconfig-2.14.2"
emit_pc zlib 1.3.1 z "$work/headers/usr/include"

printf '%s\n' '[binaries]' "c = ['clang', '--target=aarch64-linux-gnu']" "ar = 'llvm-ar'" "strip = 'llvm-strip'" "pkg-config = '/usr/bin/pkg-config'" \
    '[host_machine]' "system = 'linux'" "cpu_family = 'aarch64'" "cpu = 'armv8.2-a'" "endian = 'little'" \
    '[properties]' 'needs_exe_wrapper = true' "pkg_config_libdir = '$work/pkgconfig'" \
    '[built-in options]' "c_args = ['-march=armv8.2-a', '-fstack-protector-strong']" \
    "c_link_args = ['-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" > cross.ini

unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR
mapfile -t flags < <(python3 - "$src" <<'PY'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
option_file = next(path for path in (root / 'meson.options', root / 'meson_options.txt') if path.is_file())
content = option_file.read_text()
parts = re.split(r"\boption\s*\(\s*['\"]([\w-]+)['\"]\s*,", content)
options = dict(zip(parts[1::2], parts[2::2]))
enabled = ('png', 'zlib', 'fontconfig', 'freetype', 'pdf', 'ps', 'svg', 'script')
disabled = ('tests', 'gtk_doc', 'xcb', 'xlib', 'xlib-xcb', 'glib', 'tee', 'xml', 'quartz', 'dwrite', 'win32')
for name in enabled + disabled:
    if name not in options:
        continue
    kind = re.search(r"\btype\s*:\s*['\"](feature|boolean)['\"]", options[name])
    if kind is not None:
        value = ('enabled' if name in enabled else 'disabled') if kind[1] == 'feature' else ('true' if name in enabled else 'false')
        print(f'-D{name}={value}')
PY
)
meson setup output "$src" --cross-file cross.ini --prefix /usr --libdir lib64 --buildtype custom -Doptimization=2 -Ddebug=false -Db_ndebug=true \
    --wrap-mode=nofallback -Dauto_features=disabled "${flags[@]}"
ninja -C output -j8 src/libcairo.so.2.11804.4

llvm-strip -o stage/libcairo.so.2 output/src/libcairo.so.2.11804.4
patchelf --remove-rpath stage/libcairo.so.2
llvm-strip -o stage/libbase-core.so "$build/out/aarch64/lib/libbase-core.so"
llvm-strip -o stage/libre2.so.11 "$build/staging-re2/libre2.so.11"
llvm-strip -o stage/libgobject-2.0.so.0 "$port/aarch64-link/libgobject-2.0.so.0.7600.4"
patchelf --remove-rpath stage/libgobject-2.0.so.0
llvm-strip -o stage/libffi.so.7 "$port/glib-2.76.4/build/subprojects/libffi/src/libffi.so.7.1.0"

python3 - "$root" "$work/stage" <<'PY'
import json
import re
import subprocess
import sys
from pathlib import Path

from elftools.elf.elffile import ELFFile


def info(path):
    with path.open('rb') as stream:
        elf = ELFFile(stream)
        assert elf['e_machine'] == 'EM_AARCH64' and elf['e_type'] == 'ET_DYN', path
        tags = list(elf.get_section_by_name('.dynamic').iter_tags())
        names = {t.soname for t in tags if t.entry.d_tag == 'DT_SONAME'}
        needed = {t.needed for t in tags if t.entry.d_tag == 'DT_NEEDED'}
        paths = {t.entry.d_tag for t in tags if t.entry.d_tag in {'DT_RPATH', 'DT_RUNPATH'}}
        exports = {s.name for s in elf.get_section_by_name('.dynsym').iter_symbols()
                   if s.name and s['st_shndx'] != 'SHN_UNDEF'
                   and s['st_info']['bind'] in {'STB_GLOBAL', 'STB_WEAK', 'STB_LOOS'}
                   and s['st_other']['visibility'] in {'STV_DEFAULT', 'STV_PROTECTED'}}
        return names, needed, paths, exports


root, stage = map(Path, sys.argv[1:])
summary = {}
for candidate in sorted(stage.iterdir()):
    names, needed, runpath, exports = info(candidate)
    assert names == {candidate.name} and not runpath, (candidate, names, runpath)
    assert all('/' not in name and any((p / name).is_file() for p in (stage, root / 'usr/lib64', root / 'lib64'))
               for name in needed), (candidate, needed)
    prior = root / 'usr/lib64' / candidate.name
    old_needed, old_exports = (set(), set())
    if prior.is_file():
        _, old_needed, _, old_exports = info(prior)
    disassembly = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', str(candidate)], text=True)
    suspect = re.findall(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur|xpaci|xpacd)\w*\b.*', disassembly, re.M)
    assert not suspect, (candidate, suspect[:4])
    if candidate.name in ('libcairo.so.2', 'libfontconfig.so.1'):
        helper_allowlist = {'__udivmodti4', '__udivti3'} if candidate.name == 'libcairo.so.2' else set()
        assert old_exports - exports <= helper_allowlist, (candidate, sorted(old_exports - exports))
        assert old_needed == needed, (candidate, sorted(old_needed), sorted(needed))
    summary[candidate.name] = {'needed': sorted(needed), 'added_needed': sorted(needed - old_needed),
                               'missing_reference_exports': sorted(old_exports - exports), 'bytes': candidate.stat().st_size}
    print(f'{candidate.name}: {len(old_exports - exports)} missing reference exports; {len(suspect)} flagged instructions')
(stage.parent / 'stage-elf.json').write_text(json.dumps(summary, indent=2) + '\n')
PY

python3 /mnt/e/AI2/tmp/check_elish_cairo_helpers.py "$root" "$work/stage"
sha256sum stage/*.so*
printf 'Runtime staging directory: %s/stage\n' "$work"
python3 /mnt/e/AI2/tmp/run_elish_r150_smoke.py --library-dir "$work/stage"
