from pathlib import Path
import subprocess as s, shutil, os, gzip, hashlib, time

# Use clean base instrumented-rootfs.img + EXACT build_v40_ready.py configs (which proved auto-booted UI + SSH + mnt_chrome nsfs)
# The ONLY difference in v43:
# 1) Keep exact v40 ui.conf (which worked: expect fork, minijail0 -i, etc.) and do NOT touch ui.conf after start!
# 2) Mount 2.5GB ext4 over /mnt/stateful_partition BEFORE running chromeos_startup in pre-desktop.sh so chromeos_startup mounts /var and /home/chronos on that 2.5GB ext4 -> cryptohomed sees >2GB free space!
# 3) Keep pre-desktop's exact mnt_chrome handling that worked (either ns-holder bind OR let session_manager create it). Since v40 booted with nsfs mounted and chrome://oobe/oobe running fine, keep that exact behavior and just test guest login!

src = Path('/mnt/e/AI2/tmp/build_v40_ready.py').read_text()

# ONLY insert the 2.5GB /mnt/stateful_partition mount before `chromeos_startup` line in pre_sh!
anchor = 'TERM=xterm timeout 25 chromeos_startup --verbosity=1 --encrypted_stateful'
add_fs = '''# Mount 2.5GB ext4 onto /mnt/stateful_partition before chromeos_startup (so /var and /home/chronos and stateful have >2GB free space)
mkdir -p /mnt/stateful_partition
dd if=/dev/zero of=/tmp/stateful2g.img bs=1M count=2500 status=none
mkfs.ext4 -F -q /tmp/stateful2g.img
mount -o loop /tmp/stateful2g.img /mnt/stateful_partition
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
chown chronos:chronos /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition 2>/dev/null || true
chmod 0755 /mnt/stateful_partition/var /mnt/stateful_partition/home
echo "stateful loop mounted:" $(df -h /mnt/stateful_partition | tail -n 1)

''' + anchor
assert anchor in src, 'anchor missing'
src = src.replace(anchor, add_fs, 1)

# Also mount a 1.5GB ext4 over /home/.shadow right after chromeos_startup? chromeos_startup mounts /var and /home/chronos via mount(1), and /home/.shadow is on rootfs (rootfs is on 2.6GB loop with 330MB free!). Where does cryptohome put guest vaults? Guest vault is ephemeral: loop device file stored in /mnt/stateful_partition/unencrypted/ephemeral or /home/.shadow? For EPHEMERAL guest, cryptohome creates a sparse image in `/mnt/stateful_partition/ephemeral` or mounts tmpfs/ext4 at `/run/cryptohome/ephemeral_mount` and bind-mounts `/home/chronos/user`! Putting /mnt/stateful_partition on 2.5GB loop solves it. Also ensure /home/.shadow not checked for space.

out_py = Path('/mnt/e/AI2/tmp/build_v43_run.py')
out_py.write_text(src)
s.run(['python3', '-u', '-B', str(out_py)], check=True, timeout=900)
