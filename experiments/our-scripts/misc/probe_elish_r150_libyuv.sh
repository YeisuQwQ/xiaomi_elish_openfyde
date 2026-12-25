set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
tools=/mnt/e/AI2/tmp
out="$source/out_arm64-generic/Release"
libyuv="$source/third_party/libyuv"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
probe_dir=$(mktemp -d "$base/tmp/libyuv-isa.XXXXXXXX")
yuv_libs=("$out/obj/third_party/libyuv/libyuv_neon.a" "$out/obj/third_party/libyuv/libyuv_sve.a" "$out/obj/third_party/libyuv/libyuv_internal.a")
PATH="$llvm:$PATH" /usr/bin/aarch64-linux-gnu-gcc -march=armv8.2-a+norcpc -O2 -Wall -Wextra -Werror -static -I"$libyuv/include" \
    "$tools/elish_r150_libyuv_probe.c" -Wl,--start-group "${yuv_libs[@]}" -Wl,--end-group -lm -pthread \
    -fuse-ld=lld -o "$probe_dir/libyuv-probe"
{
    for cpu in cortex-a76 max; do
        printf 'QEMU model: %s\n' "$cpu"
        timeout 30 /usr/bin/qemu-aarch64 -cpu "$cpu" "$probe_dir/libyuv-probe"
    done
} | tee "$base/logs/chrome-r150-libyuv-isa-runtime.log"
printf 'Probe binary: %s\n' "$probe_dir/libyuv-probe"
