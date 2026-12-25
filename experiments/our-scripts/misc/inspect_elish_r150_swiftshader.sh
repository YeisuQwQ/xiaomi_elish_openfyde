set -euo pipefail
bash /mnt/e/AI2/tmp/mount_elish_r150_build_volume.sh >/dev/null
out=/mnt/elish-r150-build/r150/chrome/src/out_arm64-generic/Release
echo '--- swiftshader / angle in out ---'
ls -l "$out" | grep -Ei 'swiftshader|EGL|GLES|vulkan|icd|vk_' || true
echo '--- rootfs dri links ---'
r=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs
ls -l "$r/usr/lib64/dri" 2>/dev/null || true
ls -l "$r/usr/lib64/libEGL.so.1.0.0" "$r/usr/lib64/libGLESv2.so.2.0.0" 2>/dev/null || true
echo '--- rootfs vulkan ---'
ls -l "$r/usr/share/vulkan/icd.d" "$r/etc/vulkan/icd.d" 2>/dev/null || true
