set -euo pipefail
f=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/lib64/libgallium-26.1.8.so
aarch64-linux-gnu-nm -D --defined-only "$f" 2>/dev/null | grep -iE 'driDriverGetExtensions|swrast|kms' | head -n 30 || true
