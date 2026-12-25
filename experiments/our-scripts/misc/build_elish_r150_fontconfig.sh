set -euo pipefail

port=/home/yeisu/chromaos-port
base="$port/platform2-build-r150"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
overlay=https://chromium.googlesource.com/chromiumos/overlays/chromiumos-overlay/+/9177b46f65284774e9a6b32247764d14a8836343/media-libs/fontconfig/files
work=$(mktemp -d "$base/fontconfig-r150.XXXXXXXX")
printf 'Build directory: %s\n' "$work"
cd "$work"

fetch_distfile() {
    local name=$1 checksum=$2 url
    shift 2
    for url in "$@"; do
        if curl -fsSL --max-time 45 "$url" -o "$name" && printf '%s  %s\n' "$checksum" "$name" | sha512sum -c -; then
            return 0
        fi
    done
    return 1
}

name=fontconfig-2.14.2.tar.xz
fetch_distfile "$name" 23483e0ae6aa7589fd37f9949a4cf951c5bff981739dbb446881e4cea86a208c0ab31e2358666eac724af1dc6a689a42733a7ce91cd3e76d8d91eacedb318085 \
    "https://storage.googleapis.com/chromeos-localmirror/distfiles/$name" \
    "https://www.freedesktop.org/software/fontconfig/release/$name" \
    "https://sources.buildroot.net/fontconfig/$name"
tar -xf "$name"

name=freetype-2.13.3.tar.xz
fetch_distfile "$name" 600828d7756c8cfa974448ef34ee0db573fb8cfdb2dc1e0358b63c44a03bfd7e3d4384424b9cc5e4749034f60231a550c4b7fcb46694fcacea218787ce305504 \
    "https://storage.googleapis.com/chromeos-localmirror/distfiles/$name" \
    "https://download.savannah.gnu.org/releases/freetype/$name" \
    "https://sources.buildroot.net/freetype/$name"
tar -xf "$name"

mkdir patches pkgconfig target-lib expat-include tools
for patch in fonts-config mtime sysroot relative-symlinks; do
    name="fontconfig-2.14.2-$patch.patch"
    curl -fsSL --max-time 25 "$overlay/$name?format=TEXT" | base64 -d > "patches/$name"
    git -C fontconfig-2.14.2 apply --check "$work/patches/$name"
    git -C fontconfig-2.14.2 apply "$work/patches/$name"
done

if ! command -v gperf >/dev/null; then
    apt-get download gperf
    debs=(gperf_*.deb)
    test "${#debs[@]}" -eq 1
    dpkg-deb -x "${debs[0]}" tools
    export PATH="$work/tools/usr/bin:$PATH"
fi
gperf --version
test -r /usr/include/expat.h
test -r /usr/include/expat_external.h
cp /usr/include/expat.h /usr/include/expat_external.h expat-include/
test -r "$root/usr/lib64/libfreetype.so.6"
test -r "$root/usr/lib64/libexpat.so.1"
ln -s "$root/usr/lib64/libfreetype.so.6" target-lib/libfreetype.so
ln -s "$root/usr/lib64/libexpat.so.1" target-lib/libexpat.so

printf 'Name: FreeType\nDescription: Target FreeType ABI\nVersion: 26.2.20\nLibs: -L%s/target-lib -lfreetype\nCflags: -I%s/freetype-2.13.3/include\n' "$work" "$work" > pkgconfig/freetype2.pc
printf 'Name: Expat\nDescription: Target Expat ABI\nVersion: 2.1.0\nLibs: -L%s/target-lib -lexpat\nCflags: -I%s/expat-include\n' "$work" "$work" > pkgconfig/expat.pc

printf '%s\n' '[binaries]' "c = ['clang', '--target=aarch64-linux-gnu']" "ar = 'llvm-ar'" "strip = 'llvm-strip'" "pkg-config = '/usr/bin/pkg-config'" \
    '[host_machine]' "system = 'linux'" "cpu_family = 'aarch64'" "cpu = 'armv8.2-a'" "endian = 'little'" \
    '[properties]' 'needs_exe_wrapper = true' "pkg_config_libdir = '$work/pkgconfig'" \
    '[built-in options]' "c_args = ['-march=armv8.2-a', '-fstack-protector-strong']" \
    "c_link_args = ['-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" > cross.ini

unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR
meson setup output fontconfig-2.14.2 --cross-file cross.ini --prefix /usr --libdir lib64 --buildtype release -Doptimization=2 \
    -Ddoc=disabled -Ddoc-txt=disabled -Ddoc-html=disabled -Ddoc-man=disabled -Ddoc-pdf=disabled -Dnls=disabled -Dtests=disabled -Dcache-build=disabled \
    -Dbaseconfig-dir=/etc/fonts -Dcache-dir=/usr/share/cache/fontconfig -Ddefault-fonts-dirs=/usr/share/fonts \
    -Dconfig-dir=/etc/fonts/conf.d -Dtemplate-dir=/etc/fonts/conf.avail
ninja -C output -j6 src/libfontconfig.so.1.13.0

mkdir -p "$base/staging-fontconfig"
lib="$base/staging-fontconfig/libfontconfig.so.1"
test ! -e "$lib"
llvm-strip -o "$lib" output/src/libfontconfig.so.1.13.0
readelf -h -dW "$lib"
python3 - "$lib" <<'PY'
import re
import subprocess
import sys

path = sys.argv[1]
disassembly = subprocess.check_output(['llvm-objdump', '-d', '--no-show-raw-insn', path], text=True)
hits = re.findall(r'^\s*[0-9a-f]+:\s+(?:ldapur|stlur)\w*\b.*', disassembly, re.M)
if hits:
    raise SystemExit('\n'.join(hits[:12]))
print('Executable scan: no LDAPUR/STLUR instructions')
PY
sha256sum "$lib"
