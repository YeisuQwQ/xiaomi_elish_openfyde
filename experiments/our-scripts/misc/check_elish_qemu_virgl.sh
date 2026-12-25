set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
q=$lab/qemu-local/usr/bin/qemu-system-aarch64
lib=$lab/qemu-local/usr/lib/x86_64-linux-gnu
ls "$lib" | grep -Ei 'virgl|libEGL|libGL|gbm|llvmpipe|dri' | head -n 30 || true
LD_LIBRARY_PATH="$lib" "$q" -device help 2>/dev/null | grep -i 'virtio-gpu' || true
strings -a "$q" | grep -i 'virglrenderer\|virtio-gpu-gl' | sort -u | head -n 10 || true
