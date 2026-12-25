
from pathlib import Path
import subprocess as s
root_img = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
s.run(['bash', '-c', 'mkdir -p /tmp/ro-ui2 && mount -o ro,loop ' + root_img + ' /tmp/ro-ui2 >/dev/null 2>&1'], check=True)
orig_ui = Path('/tmp/ro-ui2/etc/init/ui.conf').read_text()
s.run(['bash', '-c', 'umount -l /tmp/ro-ui2 >/dev/null 2>&1 || true'], check=False)
Path('/mnt/e/AI2/tmp/ui_orig_clean.conf').write_text(orig_ui)
