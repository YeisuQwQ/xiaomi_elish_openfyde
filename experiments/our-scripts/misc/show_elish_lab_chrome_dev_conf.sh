set -euo pipefail
img=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-okmu2rx4/instrumented-rootfs.img
debugfs -R 'cat /etc/chrome_dev.conf' "$img" 2>/dev/null | tail -n 30
