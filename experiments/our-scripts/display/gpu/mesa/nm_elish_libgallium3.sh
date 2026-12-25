set -euo pipefail
f=/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/usr/lib64/libgallium-26.1.8.so
aarch64-linux-gnu-nm -D --defined-only "$f" 2>/dev/null | grep -iE 'DriverGet|Extension|swrast|virgl|svga|kms' | head -n 40 || true
echo ---
strings -a "$f" | grep -iE 'kms_swrast|swrast_dri|kms_dri|virgl_dri|svga_dri' | sort -u | head -n 20 || true
