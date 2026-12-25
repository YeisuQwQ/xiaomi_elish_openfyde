set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
tools=/mnt/e/AI2/tmp
out=out_arm64-generic/Release
libyuv="$source/third_party/libyuv"
ninja="$source/third_party/ninja/ninja"
audit="$base/logs/chrome-r150-isa-defaults.json"
cd "$source"
mapfile -t examples < <(python3 -c 'import json, sys; print("\n".join(item["object"] for item in json.load(open(sys.argv[1]))["specialized"]))' "$audit")
[[ ${#examples[@]} == 19 ]]
yuv_archives=(obj/third_party/libyuv/libyuv_neon.a obj/third_party/libyuv/libyuv_sve.a obj/third_party/libyuv/libyuv_internal.a)
"$ninja" -C "$out" -j 4 "${yuv_archives[@]}" "${examples[@]}" 2>&1 | tee "$base/logs/chrome-r150-isa-sample-build.log"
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
printf 'Probe binary: %s\n' "$probe_dir/libyuv-probe"
