set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
q=$lab/qemu-local/usr/bin/qemu-system-aarch64
echo '--- qemu-local libs ---'
find "$lab/qemu-local" -maxdepth 5 -type f -o -type l | grep -Ei 'virgl|libEGL|libGL|gbm|llvmpipe|dri|epoxy' | head -n 30 || true
echo '--- ldd ---'
LD_LIBRARY_PATH="$lab/qemu-local/usr/lib/x86_64-linux-gnu" ldd "$q" 2>/dev/null | grep -Ei 'virgl|EGL|GL|gbm|not found' | head -n 20 || true
echo '--- system mesa ---'
ldconfig -p 2>/dev/null | grep -Ei 'virglrenderer|libEGL\.so|libgbm\.so|libGL\.so' | head -n 10 || true
