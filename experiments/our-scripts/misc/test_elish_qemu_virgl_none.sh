set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
cd "$lab/qemu-local"
export LD_LIBRARY_PATH="$PWD/usr/lib/x86_64-linux-gnu"
export QEMU_MODULE_DIR="$PWD/usr/lib/x86_64-linux-gnu/qemu"
export LIBGL_ALWAYS_SOFTWARE=1
export EGL_PLATFORM=surfaceless
set +e
timeout 8 ./usr/bin/qemu-system-aarch64 -L usr/share/qemu -machine virt -accel tcg -cpu max -display none -device virtio-gpu-gl-pci -nodefaults -S -monitor none -serial none > /tmp/qemu-virgl-test2.log 2>&1
rc=$?
set -e
printf 'rc=%s\n' "$rc"
head -n 20 /tmp/qemu-virgl-test2.log
