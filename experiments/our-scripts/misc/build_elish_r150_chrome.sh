set -euo pipefail

volume=/mnt/elish-r150-build
base="$volume/r150"
source="$base/chrome/src"
tools=$(dirname "$(realpath "$0")")
pin=ecc01deb9f16701663d9e1874aeca96216406b5b
sdk_version=R150-16700.56.0
mode=${1:-prepare}
[[ "$mode" == prepare || "$mode" == build ]]
[[ "$(findmnt -n -o UUID --mountpoint "$volume")" == 8e4fa566-a353-4a1b-9ed7-7b8bcadd4fe2 ]]
[[ -r "$base/CHROMIUM-DEPS-VERIFIED" && "$(<"$base/CHROMIUM-DEPS-VERIFIED")" == "$pin" ]]
[[ "$(git -C "$source" rev-parse HEAD)" == "$pin" ]]
[[ "$(git -C "$source/third_party/chromite" rev-parse HEAD)" == 308a7935ee31216cadbe868b496f9321902336d8 ]]
test -s "$base/sdk/SDK-SHA256SUMS"
exec 9>"$base/chrome-build.lock"
flock -n 9
libyuv="$source/third_party/libyuv"
[[ "$(git -C "$libyuv" rev-parse --show-toplevel)" == "$libyuv" &&
   "$(git -C "$libyuv" rev-parse HEAD)" == 8aeb3a9ca36341a640528e59b34b5d641080dca8 ]]
apply_isa_patch() {
    local tree=$1 patch=$2
    if git -C "$tree" apply --reverse --check "$patch" >/dev/null 2>&1; then
        return 0
    fi
    git -C "$tree" apply --check --whitespace=error "$patch"
    git -C "$tree" apply --whitespace=error "$patch"
}
apply_isa_patch "$source" "$tools/elish-r150-chrome-isa-defaults.patch"
apply_isa_patch "$libyuv" "$tools/elish-r150-libyuv-isa-defaults.patch"
export PATH="$base/depot_tools:$PATH" DEPOT_TOOLS_UPDATE=0 DEPOT_TOOLS_METRICS=0
export TMPDIR="$base/tmp" XDG_CACHE_HOME="$base/cache/xdg" XDG_CONFIG_HOME="$base/cache/config" XDG_STATE_HOME="$base/cache/state"
export CIPD_CACHE_DIR="$base/cache/cipd"
sdk_cache="$base/cache/cros"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME" "$CIPD_CACHE_DIR" "$sdk_cache" "$base/logs"
sdk_cache_link="$source/build/cros_cache"
[[ "$(realpath -e -- "$source/build")" == "$source/build" ]]
[[ "$(realpath -e -- "$sdk_cache")" == "$sdk_cache" ]]
if [[ ! -e "$sdk_cache_link" && ! -L "$sdk_cache_link" ]]; then
    ln -sT -- "$sdk_cache" "$sdk_cache_link"
fi
if [[ ! -L "$sdk_cache_link" || "$(realpath -e -- "$sdk_cache_link")" != "$sdk_cache" ]]; then
    printf 'Unexpected SDK cache path: %s\n' "$sdk_cache_link" >&2
    exit 1
fi
cd "$source"

clang="$source/third_party/llvm-build/Release+Asserts/bin/clang"
gn="$source/buildtools/linux64/gn"
ninja="$source/third_party/ninja/ninja"
cros="$source/third_party/chromite/bin/cros"
test -x "$clang"
test -x "$gn"
test -x "$ninja"
test -x "$cros"
"$cros" chrome-sdk --help > "$base/logs/chrome-r150-sdk-help.log"
python3 - "$base/logs/chrome-r150-sdk-help.log" <<'PY'
import sys
from pathlib import Path

help_text = Path(sys.argv[1]).read_text()
for option in ('--board', '--use-external-config', '--version', '--no-use-remoteexec', '--official', '--nogn-gen', '--gn-extra-args'):
    assert option in help_text, f'R150 chrome-sdk did not advertise {option}'
PY
"$clang" --version | tee "$base/logs/chrome-r150-clang-version.log"
"$gn" --version | tee "$base/logs/chrome-r150-gn-version.log"
"$ninja" --version | tee "$base/logs/chrome-r150-ninja-version.log"
printf '%s\n' 'int elish_load(const int *p) { return __atomic_load_n(p, __ATOMIC_ACQUIRE); }' \
    | "$clang" --target=aarch64-cros-linux-gnu -mcpu=generic -march=armv8.2-a+norcpc -O2 -S -x c - -o "$base/logs/chrome-r150-compiler-probe.s"
python3 - "$base/logs/chrome-r150-compiler-probe.s" <<'PY'
import re
import sys
from pathlib import Path

asm = Path(sys.argv[1]).read_text()
assert re.search(r'^\s*ldar\s+', asm, re.M), asm
assert not re.search(r'^\s*(?:ldapr|ldapur|stlur)\w*\s+', asm, re.M), asm
print('Chromium-pinned Clang emits LDAR for the target ISA')
PY

gn_extra='cros_arm64_arch_as_default=true cros_target_cpu_arch="armv8.2-a+norcpc" cros_target_extra_cflags="-pipe -ffunction-sections -fdata-sections" cros_target_extra_cxxflags="-pipe -ffunction-sections -fdata-sections"'
out=out_arm64-generic/Release
sdk_rc="$sdk_cache/elish-sdk.bashrc"
if [[ ! -e "$sdk_rc" ]]; then (set -o noclobber; : > "$sdk_rc"); fi
[[ -f "$sdk_rc" && ! -L "$sdk_rc" && ! -s "$sdk_rc" ]]
"$cros" --cache-dir "$sdk_cache" chrome-sdk --board=arm64-generic --use-external-config \
    --version="$sdk_version" --no-use-remoteexec --official --nogn-gen --bashrc="$sdk_rc" --gn-extra-args="$gn_extra" -- \
    /usr/bin/python3 "$tools/gen_elish_r150_chrome_gn.py" "$gn" "$out" \
    2>&1 | tee "$base/logs/chrome-r150-gn-isa-defaults.log"
test -f "$out/build.ninja"
test -f "$out/args.gn"
audit="$base/logs/chrome-r150-isa-defaults.json"
python3 -B "$tools/check_elish_r150_chrome_isa.py" "$ninja" "$clang" "$out" "$audit"
printf '%s\n' "$pin" > "$base/CHROMIUM-GN-VERIFIED"
if [[ "$mode" == build ]]; then
    available=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    ((available > 8 * 1024 * 1024))
    jobs=${ELISH_CHROME_JOBS:-4}
    [[ "$jobs" =~ ^[1-8]$ ]]
    samples=$(python3 -c 'import json, sys; print("\n".join(item["object"] for item in json.load(open(sys.argv[1]))["specialized"]))' "$audit")
    mapfile -t examples <<< "$samples"
    [[ ${#examples[@]} == 19 ]]
    yuv_archives=(obj/third_party/libyuv/libyuv_neon.a obj/third_party/libyuv/libyuv_sve.a obj/third_party/libyuv/libyuv_internal.a)
    "$ninja" -C "$out" -j "$jobs" "${yuv_archives[@]}" "${examples[@]}" 2>&1 | tee "$base/logs/chrome-r150-isa-sample-build.log"
    probe_dir=$(mktemp -d "$base/tmp/libyuv-isa.XXXXXXXX")
    yuv_libs=("$out/${yuv_archives[0]}" "$out/${yuv_archives[1]}" "$out/${yuv_archives[2]}")
    /usr/bin/aarch64-linux-gnu-gcc -march=armv8.2-a+norcpc -O2 -Wall -Wextra -Werror -static -I"$libyuv/include" \
        "$tools/elish_r150_libyuv_probe.c" -Wl,--start-group "${yuv_libs[@]}" -Wl,--end-group -lstdc++ -lm -pthread \
        -o "$probe_dir/libyuv-probe"
    {
        for cpu in cortex-a76 max; do
            printf 'QEMU model: %s\n' "$cpu"
            timeout 30 /usr/bin/qemu-aarch64 -cpu "$cpu" "$probe_dir/libyuv-probe"
        done
    } | tee "$base/logs/chrome-r150-libyuv-isa-runtime.log"
    "$ninja" -C "$out" -j "$jobs" chrome 2>&1 | tee "$base/logs/chrome-r150-build-isa-defaults.log"
    test -s "$out/chrome"
    readelf -h "$out/chrome"
    sha256sum "$out/chrome"
fi
