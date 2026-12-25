set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
mod="$lab/qemu-local/usr/lib/x86_64-linux-gnu/qemu"
for f in hw-display-virtio-gpu-gl.so ui-egl-headless.so ui-opengl.so; do
    cp -a "/usr/lib/x86_64-linux-gnu/qemu/$f" "$mod/$f"
done
export LD_LIBRARY_PATH="$lab/qemu-local/usr/lib/x86_64-linux-gnu"
ldd "$mod/hw-display-virtio-gpu-gl.so" 2>&1 | grep -E 'not found|virgl|epoxy|gbm|EGL' || true
cd "$lab/qemu-local"
export QEMU_MODULE_DIR="$mod"
export LIBGL_ALWAYS_SOFTWARE=1
export EGL_PLATFORM=surfaceless
set +e
timeout 10 ./usr/bin/qemu-system-aarch64 -L usr/share/qemu -machine virt -accel tcg -cpu max -display egl-headless -device virtio-gpu-gl-pci -nodefaults -S -monitor none -serial none > /tmp/qemu-virgl-test.log 2>&1
rc=$?
set -e
printf 'rc=%s\n' "$rc"
head -n 20 /tmp/qemu-virgl-test.log
