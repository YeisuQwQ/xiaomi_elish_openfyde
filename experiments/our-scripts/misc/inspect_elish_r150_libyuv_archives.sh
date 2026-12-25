set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
cd "$source"
for a in libyuv_neon.a libyuv_sve.a libyuv_internal.a; do
    f="$out/obj/third_party/libyuv/$a"
    printf '%s: ' "$a"
    ls -l "$f" | awk '{print $5, $1}'
    head -c 8 "$f" | od -An -c
    "$llvm/llvm-ar" t "$f" | wc -l
    "$llvm/llvm-nm" --defined-only "$f" 2>&1 | head -n 3 || true
done
ls "$llvm" | grep -E '^(ld\.lld|llvm-ranlib|llvm-ar|llvm-objdump|llvm-readelf|llvm-nm)$' || true
