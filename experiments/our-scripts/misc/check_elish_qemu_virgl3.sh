set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
q=$lab/qemu-local/usr/bin/qemu-system-aarch64
echo '--- usr/lib dirs ---'
find "$lab/qemu-local/usr/lib" -maxdepth 2 -type d | head -n 20
echo '--- ldd full ---'
LD_LIBRARY_PATH="$lab/qemu-local/usr/lib/x86_64-linux-gnu" ldd "$q" 2>&1 | head -n 80
echo '--- virgl symbols ---'
strings -a "$q" | grep -E 'virgl|virglrenderer' | sort -u | head -n 20
