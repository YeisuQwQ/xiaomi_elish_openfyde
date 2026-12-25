set -euo pipefail
f=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/lib64/libgallium-26.1.8.so
aarch64-linux-gnu-nm -D --defined-only "$f" 2>/dev/null | head -n 20
echo ---
aarch64-linux-gnu-nm -D --defined-only "$f" 2>/dev/null | grep -iE 'dri|gallium|virgl|svga|swrast' | head -n 30
echo ---
ls -l /home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/lib64/dri
