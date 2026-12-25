set -euo pipefail
img=/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-okmu2rx4/instrumented-rootfs.img
for p in /bin/sh /bin/ps /usr/bin/ps /bin/tail /usr/bin/tail /bin/date /usr/bin/date /bin/cat /usr/bin/cat /dev/console /dev/ttyAMA0 /etc/chrome_dev.conf /etc/init/ui.conf; do
    printf '%s: ' "$p"
    debugfs -R "stat $p" "$img" 2>/dev/null | grep -E 'Type:|Inode:' | head -n 1 || echo missing
done
