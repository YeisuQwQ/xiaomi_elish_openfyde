set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
sdk="$base/sdk"
sysroot="$sdk/extracted/sysroot"
toolchain="$sdk/extracted/toolchain"
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
test -s "$sdk/SDK-SHA256SUMS"
test "$(<"$sysroot/usr/share/libchrome/BASE_VER")" = 1637537
test -s "$sysroot/lib64/ld-linux-aarch64.so.1"
test -s "$sysroot/usr/lib64/libc.so"
work=$(mktemp -d "$base/sdk-probe.XXXXXXXX")
export TMPDIR="$work"
python3 - "$toolchain" <<'PY' > "$work/compiler-paths"
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve(strict=True)
for name in ('aarch64-cros-linux-gnu-clang', 'aarch64-cros-linux-gnu-clang++'):
    wrapper = root / 'usr/bin' / name
    if not wrapper.is_file() or not wrapper.resolve(strict=True).is_relative_to(root):
        raise SystemExit(f'Missing official toolchain wrapper: {wrapper}')
    print(wrapper)
PY
mapfile -t bin < "$work/compiler-paths"
[[ ${#bin[@]} == 2 ]]
cc=${bin[0]}
cxx=${bin[1]}
"$cc" --version | tee "$work/compiler-version.txt"
flags=(--target=aarch64-cros-linux-gnu "--sysroot=$sysroot" -mcpu=generic -march=armv8.2-a+norcpc -O2)
cat > "$work/probe.cc" <<'CPP'
#include <atomic>
#include <cstdio>

extern "C" __attribute__((noinline)) int elish_load(const std::atomic<int> &value) {
    return value.load(std::memory_order_acquire);
}

int main() {
    const std::atomic<int> value{870};
    int observed = elish_load(value);
    if (observed != 870) return 1;
    std::printf("R150 sysroot C++ arm64 runtime: %d\n", observed);
}
CPP
"$cxx" "${flags[@]}" -std=c++20 -stdlib=libc++ -S "$work/probe.cc" -o "$work/probe.s"
"$cxx" "${flags[@]}" -std=c++20 -stdlib=libc++ -fuse-ld=lld -Wl,-z,now,-z,relro "$work/probe.cc" -o "$work/probe"
python3 - "$work/probe.s" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text()
assert re.search(r'^\s*ldar\s+', text, re.M), 'Expected an acquire load in the generated assembly'
assert not re.search(r'^\s*(?:ldapr|ldapur|stlur)\w*\s+', text, re.M), 'RCpc instruction unexpectedly emitted'
print('Actual R150 SDK compiler emitted LDAR, not LDAPR/LDAPUR/STLUR')
PY
readelf -h -dW "$work/probe" > "$work/probe-elf.txt"
env -i PATH=/usr/bin:/bin LC_ALL=C qemu-aarch64 -cpu cortex-a76 -L "$sysroot" \
    "$sysroot/lib64/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$sysroot/lib64:$sysroot/usr/lib64" "$work/probe" \
    | tee "$work/runtime.log"
printf 'SDK compiler/sysroot probe verified: %s\n' "$work"
