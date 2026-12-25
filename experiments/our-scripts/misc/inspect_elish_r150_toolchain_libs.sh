set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
base=/mnt/elish-r150-build/r150
source="$base/chrome/src"
out="$source/out_arm64-generic/Release"
llvm="$source/third_party/llvm-build/Release+Asserts/bin"
echo '--- cross gcc libs ---'
ls -d /usr/lib/gcc-cross/aarch64-linux-gnu/* 2>/dev/null || true
ls /usr/aarch64-linux-gnu/lib 2>/dev/null | grep -E 'stdc|gcc' || true
echo '--- commands ---'
ls /usr/bin/aarch64-linux-gnu-* 2>/dev/null | tr '\n' ' '; echo
echo '--- undefined symbols in libyuv archives ---'
for a in libyuv_neon.a libyuv_sve.a libyuv_internal.a; do
    "$llvm/llvm-nm" -u "$out/obj/third_party/libyuv/$a" 2>/dev/null
done | awk '{print $NF}' | sort -u | grep -Ev '^(__aeabi_|__cxa_|_Z|__gxx|__Unwind|__stack_chk)' | head -n 80
echo '--- cros sysroot stdc ---'
sysroot=$(ls -d "$source"/build/cros_cache/chrome-sdk/symlinks/*sysroot* 2>/dev/null | head -n 1)
printf 'sysroot=%s\n' "$sysroot"
find "$sysroot" -name 'libstdc++*' 2>/dev/null | head -n 5 || true
