set -euo pipefail

port=/home/yeisu/chromaos-port
baseline="$port/platform2-build"
out="$port/platform2-build-r150"
ref="$port/xiaomi-elish-linux/build/fw-work/rootfs"
sdk="$port/third_party_fetch/perfetto_r150_ca4508e8/out/elish-sdk"
pin=993f2111c60039607e1421f8dc0152fc1c73d2b9
test "$(git -C "$baseline/libchrome" rev-parse HEAD)" = "$pin"
test "$(<"$ref/usr/share/libchrome/BASE_VER")" = 1637537
test -s "$ref/usr/lib64/libabseil_dll.so.2401.0.0"
mkdir "$out"
cd "$out"

cp -a "$baseline/.gn" "$baseline/common-mk" .
rsync -a --exclude='/.git' --exclude='/third_party/perfetto/include/perfetto/perfetto.h' \
  "$baseline/libchrome/" libchrome/
git -C "$baseline/libchrome" diff --binary HEAD > baseline-libchrome.patch
printf '%s\n' "$pin" > libchrome-source-revision
mkdir pkgconfig abi-link
cp "$port/aarch64-pkgconfig/"*.pc pkgconfig/
ln -s "$ref/usr/lib64/libabseil_dll.so.2401.0.0" abi-link/libabseil_dll.so

linux_files=(--include=base/native_library.cc --include=base/native_library.h --include=base/native_library_posix.cc)
native=libchrome_tools/patches/long-term-3100-Revert-base-remove-support-for-RTLD_DEEPBIND-in-NativeLibrary.patch
hex=libchrome_tools/patches/backward-compatibility-8700-Restore-HexEncode-const-void-overload.patch
git -C libchrome apply -C1 --check "${linux_files[@]}" "$native"
git -C libchrome apply -C1 --check "$hex"
git -C libchrome apply -C1 "${linux_files[@]}" "$native"
git -C libchrome apply -C1 "$hex"

python3 - "$port" "$baseline" "$out" "$sdk" <<'PY'
from pathlib import Path
import sys

port, baseline, out, sdk = map(Path, sys.argv[1:])

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise SystemExit(f"Expected exactly one occurrence of {old!r}")
    return text.replace(old, new, 1)

build = out / "libchrome/BUILD.gn"
build.write_text(replace_once(build.read_text(), '      "base/native_library_posix.cc",',
                             '      "base/native_library.cc",\n      "base/native_library_posix.cc",'))

proto = out / "common-mk/proto_library.gni"
text = replace_once(proto.read_text(), '"/usr/include/proto"', f'"{sdk.parent.parent}"')
text = replace_once(text, '"protoc-gen-plugin=/usr/libexec/protozero_plugin"',
                    f'"protoc-gen-plugin={sdk}/host-bin/protozero_plugin"')
proto.write_text(text)

pcdir = out / "pkgconfig"
absl = pcdir / "absl.pc"
absl.write_text(replace_once(absl.read_text(), f"libdir={port}/aarch64-link", f"libdir={out}/abi-link"))
(pcdir / "perfetto.pc").write_text(
    f"includedir={sdk}/include\nlibdir={sdk}/lib\n\n"
    "Name: perfetto\nDescription: Pinned R150 Perfetto tracing SDK\nVersion: 53.0\n"
    "Libs: -L${libdir} -lperfetto_sdk -lc++abi -pthread -lrt\nCflags: -I${includedir}\n"
)
wrapper = out / "pkg-config-cross"
wrapper.write_text(f'#!/bin/sh\nunset PKG_CONFIG_PATH PKG_CONFIG_SYSROOT_DIR\n'
                   f'export PKG_CONFIG_LIBDIR="{pcdir}"\nexec /usr/bin/pkg-config "$@"\n')
wrapper.chmod(0o755)

args = (baseline / "out/aarch64/args.gn").read_text()
args = replace_once(args, f'pkg_config = "{port}/pkg-config-cross"', f'pkg_config = "{wrapper}"')
args = replace_once(args, f'build_root = "{baseline}/out"', f'build_root = "{out}/out"')
args = replace_once(args, f'platform2_root = "{baseline}"', f'platform2_root = "{out}"')
args = replace_once(args, 'libbase_ver = "0"', 'libbase_ver = "1637537"')
args = replace_once(args, 'external_ldflags = [ "-fuse-ld=lld",',
                    f'external_ldflags = [ "-fuse-ld=lld", "-L{sdk}/lib", "-L{out}/abi-link",')
args += '\ntarget_cpu = "arm64"\nexternal_cppflags = [ "-O2", "-UNDEBUG" ]\n'
(out / "args.gn").write_text(args)
PY

"$out/pkg-config-cross" --modversion absl glib-2.0 perfetto
test ! -e libchrome/third_party/perfetto/include/perfetto/perfetto.h
printf 'Prepared %s\n' "$out"
