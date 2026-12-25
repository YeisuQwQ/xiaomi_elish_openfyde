set -euo pipefail

port=/home/yeisu/chromaos-port
output="$port/platform2-build-r150"
root="$port/xiaomi-elish-linux/build/fw-work/rootfs"
ffi="$output/gobject-ffi6-r150.e9HjPZCf/ffi-headers/include"
gvdb_pin=0854af0fdb6d527a8d1999835ac2c5059976c210
archive="$port/glib-2.76.4.tar.xz"
overlay=https://chromium.googlesource.com/chromiumos/overlays/chromiumos-overlay/+/9177b46f65284774e9a6b32247764d14a8836343/dev-libs/glib
sha=f76932dc5090a44880373228e2b162f338415d06f7c90f2950eab1a43bb191c56a1797da4d377594f6a999197fef4defb848039259cfa4105bb68288a928f5b7
tools=$(dirname "$(realpath "$0")")
printf '%s  %s\n' "$sha" "$archive" | sha512sum -c -
test -s "$ffi/ffi.h"
test -s "$ffi/ffitarget.h"
if (($# == 0)); then
    work=$(mktemp -d "$output/glib-r150.XXXXXXXX")
else
    (($# == 1))
    work=$(realpath -e -- "$1")
    [[ "$(dirname -- "$work")" == "$output" && "$work" == "$output/glib-r150."* ]]
    [[ ! -e "$work/stage/VERIFIED.sha256" ]]
fi
printf 'GLib build: %s\n' "$work"
cd "$work"
if [[ ! -d glib-2.76.4 ]]; then tar -xf "$archive"; fi
src="$work/glib-2.76.4"
mkdir -p gvdb-source pkgconfig headers target-lib stage host-tools
if [[ ! -d gvdb-source/.git ]]; then git -C gvdb-source init -q; fi
if ! git -C gvdb-source rev-parse --verify HEAD >/dev/null 2>&1; then
    GIT_TERMINAL_PROMPT=0 git -C gvdb-source -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=20 \
        fetch --depth=1 --no-tags https://github.com/GNOME/gvdb.git "$gvdb_pin"
    git -C gvdb-source switch --detach "$gvdb_pin"
fi
test "$(git -C gvdb-source rev-parse HEAD)" = "$gvdb_pin"
diff -qr --exclude=.git "$work/gvdb-source" "$src/subprojects/gvdb"
patch=glib-2.64.1-mark-gdbus-server-auth-test-flaky.patch
if [[ ! -s "$patch" ]]; then curl -fsSL --max-time 20 "$overlay/files/$patch?format=TEXT" | base64 -d > "$patch"; fi
if ! git -C "$src" apply -C1 --reverse --check "$work/$patch"; then
    git -C "$src" apply -C1 --check "$work/$patch"
    git -C "$src" apply -C1 "$work/$patch"
fi

apt-get -o Acquire::Retries=1 -o Acquire::http::Timeout=20 download libmount-dev gettext gettext-base
for package in libmount-dev_*.deb; do dpkg-deb -x "$package" headers; done
for package in gettext_*.deb gettext-base_*.deb; do dpkg-deb -x "$package" host-tools; done
mkdir -p host-bin
for name in msgfmt msgmerge xgettext; do
    printf '#!/bin/sh\nLD_LIBRARY_PATH="%s/host-tools/usr/lib/x86_64-linux-gnu" exec "%s/host-tools/usr/bin/%s" "$@"\n' \
        "$work" "$work" "$name" > "host-bin/$name"
    chmod 0755 "host-bin/$name"
done
export PATH="$work/host-bin:$PATH"
msgfmt --version
test -s "$work/headers/usr/include/libmount/libmount.h"
cp /usr/include/pcre2.h /usr/include/zlib.h /usr/include/zconf.h "$work/headers/usr/include/"

pc() {
    local module=$1 version=$2 linker=$3 filename=$4 include=$5
    local reference="$root/usr/lib64/$filename"
    test -f "$reference"
    local link="$work/target-lib/lib$linker.so"
    if [[ -L "$link" ]]; then test "$(readlink -- "$link")" = "$reference"; else ln -s "$reference" "$link"; fi
    printf 'Name: %s\nDescription: R150 runtime ABI\nVersion: %s\nLibs: -L%s/target-lib -l%s\nCflags: -I%s\n' \
        "$module" "$version" "$work" "$linker" "$include" > "$work/pkgconfig/$module.pc"
}
pc libffi 3.1 ffi libffi.so.6 "$ffi"
pc libpcre2-8 10.42 pcre2-8 libpcre2-8.so.0 "$work/headers/usr/include"
pc zlib 1.3.1 z libz.so.1 "$work/headers/usr/include"
pc mount 2.41.3 mount libmount.so.1 "$work/headers/usr/include/libmount"

printf '%s\n' '[binaries]' "c = ['clang', '--target=aarch64-linux-gnu']" "cpp = ['clang++', '--target=aarch64-linux-gnu']" \
    "ar = 'llvm-ar'" "strip = 'llvm-strip'" "pkg-config = '/usr/bin/pkg-config'" \
    '[host_machine]' "system = 'linux'" "cpu_family = 'aarch64'" "cpu = 'armv8.2-a'" "endian = 'little'" \
    '[properties]' 'needs_exe_wrapper = true' "pkg_config_libdir = '$work/pkgconfig'" \
    '[built-in options]' "c_args = ['-march=armv8.2-a', '-fstack-protector-strong']" \
    "cpp_args = ['-march=armv8.2-a']" \
    "c_link_args = ['-fuse-ld=lld', '-Wl,-z,now,-z,relro,-z,defs,-rpath-link,$root/usr/lib64:$root/lib64']" \
    "cpp_link_args = ['-nostdlib++', '-fuse-ld=lld']" > cross.ini
unset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR LD_LIBRARY_PATH LD_PRELOAD
meson_flags=()
if [[ -f build/meson-private/coredata.dat ]]; then meson_flags+=(--reconfigure); fi
if ! meson setup "${meson_flags[@]}" build "$src" --cross-file cross.ini --prefix /usr --libdir lib64 \
    -Doptimization=2 -Ddebug=false --wrap-mode=nodownload -Ddefault_library=shared \
    -Druntime_dir=/run -Dlibmount=enabled -Dselinux=disabled -Dxattr=true -Dtests=false -Dinstalled_tests=false \
    -Dnls=enabled -Dsysprof=disabled -Doss_fuzz=disabled -Dlibelf=disabled -Dmultiarch=false > configure.log 2>&1; then
    tail -45 configure.log >&2
    exit 1
fi
targets=()
for name in glib gobject gmodule gthread gio; do targets+=("$name/lib$name-2.0.so.0.7600.4"); done
if ! ninja -C build -j7 "${targets[@]}" > build.log 2>&1; then
    tail -55 build.log >&2
    exit 1
fi
for item in "${targets[@]}"; do
    name=${item##*/}
    llvm-strip --strip-debug -o "stage/$name" "build/$item"
    patchelf --remove-rpath "stage/$name"
    link="stage/${name%.7600.4}"
    if [[ -L "$link" ]]; then test "$(readlink -- "$link")" = "$name"; else ln -s "$name" "$link"; fi
done
python3 "$tools/check_elish_r150_glib_group.py" "$work"
printf 'Verified offline GLib suite: %s/stage\n' "$work"
