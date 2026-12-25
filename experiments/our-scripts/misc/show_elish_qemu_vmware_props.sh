set -euo pipefail
lab=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab
cd "$lab/qemu-local"
export LD_LIBRARY_PATH="$PWD/usr/lib/x86_64-linux-gnu"
export QEMU_MODULE_DIR="$PWD/usr/lib/x86_64-linux-gnu/qemu"
./usr/bin/qemu-system-aarch64 -device vmware-svga,help 2>&1 | head -n 30
