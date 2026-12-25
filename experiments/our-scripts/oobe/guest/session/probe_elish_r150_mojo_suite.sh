set -euo pipefail

base=/mnt/elish-r150-build/r150
sysroot="$base/sdk/extracted/sysroot"
cxx="$base/sdk/extracted/toolchain/usr/bin/aarch64-cros-linux-gnu-clang++"
ref=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs
tools=$(dirname "$(realpath "$0")")
[[ $# == 1 ]]
work=$(realpath -e -- "$1")
[[ "$(dirname -- "$work")" == "$base" && "$work" == "$base/libchrome-sdk."* ]]
[[ "$(findmnt -n -o UUID --mountpoint /mnt/elish-r150-build)" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
ulimit -c 0
bundle="$work/out/aarch64/lib"
for name in libbase-core.so libbase-crypto.so libmojo.so; do
    test -s "$bundle/$name"
done
report=$(mktemp -d "$work/mojo-verification.XXXXXXXX")
pkg=0
printf 'Mojo verification directory: %s\n' "$report"
"$cxx" --sysroot="$sysroot" -stdlib=libc++ -std=gnu++23 -march=armv8.2-a+norcpc -O2 -fuse-ld=lld \
    -Wl,-z,now,-z,relro,--allow-shlib-undefined,-rpath-link,"$sysroot/usr/lib64:$sysroot/lib64:$bundle" \
    -I"$work/libchrome" -I"$work/out/aarch64/gen/include" -I"$work/out/aarch64/gen/libchrome" \
    -I"$work/googletest/googletest/include" -I"$sysroot/usr/include/perfetto" \
    -DOS_CHROMEOS -DUSE_NSS_CERTS -DBASE_USE_PERFETTO_CLIENT_LIBRARY -DENABLE_IPCZ_ON_CHROMEOS -DCOMPONENT_BUILD \
    "$tools/elish_r150_mojo_probe.cc" "$bundle/libmojo.so" "$bundle/libbase-core.so" -pthread -o "$report/mojo-probe"

for side in original rebuilt; do
    search="$ref/lib64:$ref/usr/lib64"
    if [[ "$side" == rebuilt ]]; then search="$bundle:$search"; fi
    runner=(qemu-aarch64 -cpu cortex-a76 -L "$ref" "$ref/lib64/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$search")
    if ! env -i PATH=/usr/bin:/bin LC_ALL=C "${runner[@]}" --list "$report/mojo-probe" > "$report/$side-loader.txt" 2>&1; then
        printf 'Mojo %s dynamic resolution failed\n' "$side"
        pkg=1
        continue
    fi
    if ! python3 - "$report/$side-loader.txt" "$ref" "$bundle" "$side" <<'PY'
import re
import sys
from pathlib import Path

log, root, bundle = map(Path, sys.argv[1:4])
side = sys.argv[4]
loaded = {name: Path(path).resolve(strict=True) for name, path in
          re.findall(r'^\s*(\S+)\s*=>\s*(/[^\n]+?)\s+\(0x[0-9a-f]+\)', log.read_text(), re.M)}
for name in ('libmojo.so', 'libbase-core.so'):
    expected = bundle / name if side == 'rebuilt' else root / 'usr/lib64' / name
    assert loaded.get(name) == expected.resolve(strict=True), (side, name, loaded.get(name))
for path in loaded.values():
    assert path.is_relative_to(root) or (side == 'rebuilt' and path.is_relative_to(bundle)), path
PY
    then
        pkg=1
        continue
    fi
    rc=0
    timeout 25 env -i PATH=/usr/bin:/bin LC_ALL=C "${runner[@]}" "$report/mojo-probe" > "$report/$side-probe.txt" 2>&1 || rc=$?
    printf '%s\n' "$rc" > "$report/$side-exit.txt"
    printf 'Mojo %s IPCz roundtrip exit=%s\n' "$side" "$rc"
    if [[ "$side" == rebuilt ]]; then
        if [[ "$rc" != 0 ]] || ! grep -Fxq 'Mojo IPCz message-pipe roundtrip passed' "$report/$side-probe.txt"; then pkg=1; fi
    fi
done
python3 "$tools/check_elish_r150_mojo_suite.py" --work "$work" --report "$report/abi.json" --allow-unbuilt || pkg=1
printf 'Mojo verification logs: %s\n' "$report"
exit "$pkg"
