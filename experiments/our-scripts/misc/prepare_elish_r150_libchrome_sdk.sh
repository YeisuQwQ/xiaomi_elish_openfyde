set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
sdk="$base/sdk/extracted"
sysroot="$sdk/sysroot"
toolchain="$sdk/toolchain/usr/bin"
local=/home/yeisu/chromaos-port
libchrome_src="$local/platform2-build/libchrome"
perfetto="$local/third_party_fetch/perfetto_r150_ca4508e8"
perf_sdk="$perfetto/out/elish-sdk"
platform2_pin=c7b71803ab8bd779a8d24d41660997e328fa4cd9
libchrome_pin=993f2111c60039607e1421f8dc0152fc1c73d2b9
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
[[ "$(git -C "$libchrome_src" rev-parse HEAD)" == "$libchrome_pin" ]]
[[ "$(git -C "$perfetto" rev-parse HEAD)" == ca4508e8f261cdaf3d5b48c9381a504b99b2669a ]]
[[ "$(<"$sysroot/usr/share/libchrome/BASE_VER")" == 1637537 ]]
test -x "$toolchain/aarch64-cros-linux-gnu-clang"
test -s "$sysroot/usr/lib64/libmodp_b64.a"
test -s "$sysroot/usr/lib64/libperfetto_sdk.a"
test -x "$perf_sdk/host-bin/protozero_plugin"
mode=${1:-prepare}
[[ "$mode" == prepare || "$mode" == build ]]
if [[ $# == 2 ]]; then
    work=$(realpath -e -- "$2")
    [[ "$(dirname -- "$work")" == "$base" && "$work" == "$base/libchrome-sdk."* ]]
    if [[ ! -f "$work/SOURCES-READY" ]]; then
        [[ -f "$work/gn.log" && -f "$work/mojo-deps.log" && -f "$work/ipcz-commands.log" ]]
        [[ "$(<"$work/libchrome/BASE_VER")" == 1637537 && -f "$work/common-mk/mojom_bindings_generator.gni" ]]
        printf '%s\n%s\n' "$platform2_pin" "$libchrome_pin" > "$work/SOURCES-READY"
    fi
else
    (( $# <= 1 ))
    work=$(mktemp -d "$base/libchrome-sdk.XXXXXXXX")
fi
cd "$work"
printf 'R150 libchrome SDK build directory: %s\n' "$work"
if [[ ! -f SOURCES-READY ]]; then
    mkdir libchrome
    git -C "$libchrome_src" archive "$libchrome_pin" | tar -mxf - -C libchrome
    curl -fsSL --connect-timeout 15 --max-time 30 \
        "https://chromium.googlesource.com/chromiumos/platform2/+archive/$platform2_pin/common-mk.tar.gz" -o common-mk.tar.gz
    mkdir common-mk
    tar -mxf common-mk.tar.gz -C common-mk
    curl -fsSL --connect-timeout 15 --max-time 15 \
        "https://chromium.googlesource.com/chromiumos/platform2/+/$platform2_pin/.gn?format=TEXT" | base64 -d > .gn
    test -f common-mk/BUILDCONFIG.gn
    test "$(<libchrome/BASE_VER)" = 1637537
    (cd libchrome && python3 libchrome_tools/apply_patches.py --ebuild && python3 libchrome_tools/disable_warnings.py) \
        > patches.log 2>&1 || { tail -40 patches.log >&2; exit 1; }
    printf '%s\n%s\n' "$platform2_pin" "$libchrome_pin" > SOURCES-READY
fi
[[ "$(<SOURCES-READY)" == "$platform2_pin"$'\n'"$libchrome_pin" ]]
mkdir -p host-bin
if [[ ! -e host-bin/python ]]; then ln -s /usr/bin/python3 host-bin/python; fi
[[ "$(readlink -f host-bin/python)" == "$(readlink -f /usr/bin/python3)" ]]
export PATH="$work/host-bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
exec 8>"$work/build.lock"
flock -n 8
gtest_pin=4fe3307fb2d9f86d19777c7eb0e4809e9694dde7
gtest="$work/googletest"
if [[ ! -d "$gtest" ]]; then
    mkdir "$gtest"
    git -C "$gtest" init -q
fi
if ! git -C "$gtest" rev-parse --verify HEAD >/dev/null 2>&1; then
    GIT_TERMINAL_PROMPT=0 git -C "$gtest" -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=20 \
        fetch --no-tags --depth=1 https://chromium.googlesource.com/external/github.com/google/googletest.git "$gtest_pin"
    git -C "$gtest" switch --detach "$gtest_pin"
fi
[[ "$(git -C "$gtest" rev-parse HEAD)" == "$gtest_pin" ]]
test -s "$gtest/googletest/include/gtest/gtest_prod.h"
protobuf_archive="$work/protobuf-23.3.tar.gz"
protobuf_sha512=646af367dbc61b42e322cf0b335f360e428b272e2b1f5361b2f17c18d3dc9dddd615e1279436028b1a42275a0beadda37c2c934fc27d6c892131cc8d526d8b3b
if [[ ! -s "$protobuf_archive" ]]; then
    curl -fsSL --connect-timeout 15 --speed-limit 1024 --speed-time 60 --max-time 180 \
        https://github.com/protocolbuffers/protobuf/archive/refs/tags/v23.3.tar.gz -o "$protobuf_archive"
fi
printf '%s  %s\n' "$protobuf_sha512" "$protobuf_archive" | sha512sum -c -
protobuf_include="$work/protobuf-23.3/src"
if [[ ! -d "$protobuf_include" ]]; then
    tar -mxf "$protobuf_archive" -C "$work"
fi
[[ -s "$protobuf_include/google/protobuf/port_def.inc" && -s "$protobuf_include/google/protobuf/port_undef.inc" ]]

python3 - "$work" "$sysroot" "$toolchain" "$perfetto" "$perf_sdk" "$protobuf_include" <<'PY'
import json
import sys
from pathlib import Path

work, sysroot, toolchain, perfetto, perf_sdk, protobuf_include = map(Path, sys.argv[1:])
proto = work / 'common-mk/proto_library.gni'
content = proto.read_text()
old = '"protoc-gen-plugin=/usr/libexec/protozero_plugin"'
new = '"protoc-gen-plugin=' + str(perf_sdk / 'host-bin/protozero_plugin') + '"'
assert content.count(old) + content.count(new) == 1
content = content.replace(old, new)
old = '"/usr/include/proto",'
new = json.dumps(str(perfetto)) + ','
assert content.count(old) + content.count(new) == 1
content = content.replace(old, new)
original = '"--plugin_out=wrapper_namespace=pbzero:${root_gen_dir}/${proto_out_dir}",'
new = '"--plugin_out=wrapper_namespace=pbzero:" + rebase_path("${root_gen_dir}/${proto_out_dir}", root_build_dir),'
assert content.count(original) + content.count(new) == 1
content = content.replace(original, new)
proto.write_text(content)
mojom = work / 'common-mk/mojom_bindings_generator.gni'
content = mojom.read_text()
for marker, name in [('      "-p",\n', 'mojo_templates_dir'), ('      "-o",\n', 'mojo_templates_dir'),
                     ('             "--output-root",\n', '_mojo_output_base'),
                     ('             "--output_dir",\n', '_mojo_output_base'),
                     ('             "--bytecode_path",\n', 'mojo_templates_dir')]:
    start = content.index(marker) + len(marker)
    end = content.index('\n', start)
    indent = content[start:end].split(name, 1)[0]
    original = indent + name + ','
    new = indent + 'rebase_path(' + name + ', root_build_dir),'
    if content[start:end].strip() != 'rebase_path(' + name + ', root_build_dir),':
        assert content[start:end] == original, content[start:end]
        content = content[:start] + new + content[end:]
mojom.write_text(content)
pkg = work / 'pkg-config'
pkg.write_text('\n'.join(['#!/bin/sh', 'unset PKG_CONFIG_PATH',
                         f'export PKG_CONFIG_LIBDIR="{sysroot}/usr/lib64/pkgconfig:{sysroot}/usr/share/pkgconfig"',
                         f'export PKG_CONFIG_SYSROOT_DIR="{sysroot}"', 'exec /usr/bin/pkg-config "$@"', '']))
pkg.chmod(0o755)
value = {
    'pkg_config': str(pkg), 'sysroot': str(sysroot), 'libdir': '/usr/lib64',
    'build_root': str(work / 'out'), 'platform2_root': str(work), 'libbase_ver': '1637537',
    'platform_subdir': 'libchrome', 'target_cpu': 'arm64', 'enable_exceptions': False,
    'clang_cc': True, 'clang_cxx': True, 'ar': 'llvm-ar',
    'cc': str(toolchain / 'aarch64-cros-linux-gnu-clang'),
    'cxx': str(toolchain / 'aarch64-cros-linux-gnu-clang++') + ' -stdlib=libc++',
    'external_cppflags': ['-O2', '-mcpu=generic', '-march=armv8.2-a+norcpc', '-UNDEBUG', '-ffunction-sections', '-fdata-sections',
                          '-I' + str(work / 'googletest/googletest/include'), '-I' + str(protobuf_include)],
    'external_ldflags': ['-fuse-ld=lld', '-Wl,-O2', '-Wl,--as-needed', '-Wl,--gc-sections', '-Wl,--icf=all',
                         f'-Wl,-rpath-link,{sysroot}/usr/lib64:{sysroot}/lib64'],
}
flags = ['asan', 'fuzzer', 'msan', 'ubsan', 'ipcz', 'mojo', 'coverage', 'crypto', 'dbus', 'cros_host',
         'cros_debug', 'pigweed', 'profiling', 'tcmalloc', 'lto_experiment', 'function_elimination_experiment',
         'proto_force_optimize_speed', 'test']
active = {'ipcz', 'mojo', 'crypto', 'dbus', 'cros_debug'}
text = '\n'.join(f'{k} = {json.dumps(v)}' for k, v in value.items()) + '\nuse = {\n'
text += '\n'.join(f'  {flag} = {json.dumps(flag in active)}' for flag in flags) + '\n}\n'
out = work / 'out/aarch64'
out.mkdir(parents=True, exist_ok=True)
(out / 'gen/include/base/tracing/protos').mkdir(parents=True, exist_ok=True)
(out / 'args.gn').write_text(text)
PY

"$work/pkg-config" --modversion absl glib-2.0 perfetto nss openssl dbus-1 protobuf-lite
gn gen out/aarch64 2>&1 | tee gn.log
gn desc out/aarch64 //libchrome:mojo deps 2>&1 | tee mojo-deps.log
ninja -C out/aarch64 -t commands obj/libchrome/third_party/ipcz/src/ipcz/libmojo.local_router_link.o > ipcz-commands.log
printf 'R150 libchrome IPCz build graph generated: %s/out/aarch64\n' "$work"
if [[ "$mode" == build ]]; then
    ninja -C out/aarch64 -j7 base-core base-crypto base-dbus base-policy mojo 2>&1 | tee build.log
    for name in libbase-core.so libbase-crypto.so libbase-dbus.so libbase-policy.so libmojo.so; do
        test -s "out/aarch64/lib/$name"
        readelf -h "out/aarch64/lib/$name"
    done
fi
