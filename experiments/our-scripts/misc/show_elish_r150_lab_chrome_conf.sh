set -euo pipefail
img=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-mojo-ftstxpzz/instrumented-rootfs.img
for p in /etc/chrome_dev.conf /etc/session_manager.conf /etc/ui.conf /etc/init/ui.conf; do
    printf '=== %s\n' "$p"
    debugfs -R "cat $p" "$img" 2>/dev/null | head -n 40 || true
done
