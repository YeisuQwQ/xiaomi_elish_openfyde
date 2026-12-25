set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
source=/mnt/elish-r150-build/r150/chrome/src
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
cat "$out/vk_swiftshader_icd.json"; echo
for f in libEGL.so libGLESv2.so libvk_swiftshader.so; do
    echo "=== $f NEEDED ==="
    "$llvm/llvm-readelf" -d "$out/$f" | grep NEEDED || true
done
strings -a "$out/libEGL.so" | grep -iE 'swiftshader|libvulkan|vk_swiftshader' | sort -u | head -n 20 || true
