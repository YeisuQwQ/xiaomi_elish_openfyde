from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
root = d/'rootfs.ext4'
disk = d/'ram-fydeos-gpt.raw'
base = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-verbose-6k7w954_/instrumented-rootfs.img')

# Check if base has the instrumented startup (we know base is instrumented-rootfs.img which worked previously!)
# Let's inspect /etc/init/startup.conf and initramfs /init in base to see what made the earlier successful boots work!
m = Path('/tmp/check-base-mnt')
m.mkdir(parents=True, exist_ok=True)
s.run(['mount', '-o', 'ro,loop', str(base), str(m)], check=True)
orig_startup = (m/'etc/init/startup.conf').read_text(errors='replace')
orig_ui_pre = (m/'usr/share/cros/init/ui-pre-start').read_text(errors='replace')
s.run(['umount', str(m)], check=True)
print('=== BASE startup.conf ===')
print(orig_startup)
print('=== BASE ui-pre-start (first 30 lines) ===')
print('\n'.join(orig_ui_pre.splitlines()[:30]))
