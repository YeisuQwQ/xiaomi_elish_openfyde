
import subprocess as s
from pathlib import Path
root_img = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
s.run(['bash', '-c', 'mkdir -p /tmp/ro-ui && mount -o ro,loop ' + root_img + ' /tmp/ro-ui >/dev/null 2>&1'], check=True)
orig_ui = Path('/tmp/ro-ui/etc/init/ui.conf').read_text()
s.run(['bash', '-c', 'umount -l /tmp/ro-ui >/dev/null 2>&1 || true'], check=False)
fixed_ui = orig_ui.replace('/sbin/session_manager \\', '/sbin/session_manager --oobe-skip-to-login \\')
Path('/mnt/e/AI2/tmp/ui_clean_skip.conf').write_text(fixed_ui)
