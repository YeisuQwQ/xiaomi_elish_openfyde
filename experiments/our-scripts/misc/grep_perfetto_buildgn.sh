#!/bin/bash
cd /home/yeisu/chromaos-port/platform2-build/libchrome
echo "=== grep -i perfetto in current BUILD.gn ==="
grep -in 'perfetto' BUILD.gn | head -60
echo "=== grep -i perfetto in HEAD BUILD.gn ==="
git show HEAD:BUILD.gn | grep -in 'perfetto' | head -60
