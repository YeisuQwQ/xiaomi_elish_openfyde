set -euo pipefail
img=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-mojo-ftstxpzz/instrumented-rootfs.img
ls -l "$img"
debugfs -R 'stat /opt/google/chrome/chrome' "$img" 2>/dev/null | head -n 14 || true
echo ---
debugfs -R 'ls -l /opt/google/chrome' "$img" 2>/dev/null | head -n 60 || true
echo ---
dumpe2fs -h "$img" 2>/dev/null | grep -E 'Block count|Free blocks|Block size'
echo ---
ls -l /mnt/elish-r150-build/r150/chrome/src/out_arm64-generic/Release/ | head -n 30
