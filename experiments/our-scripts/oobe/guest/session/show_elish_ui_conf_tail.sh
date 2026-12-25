set -euo pipefail
img=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-verbose-6k7w954_/instrumented-rootfs.img
debugfs -R 'cat /etc/init/ui.conf' "$img" 2>/dev/null | tail -n 80
