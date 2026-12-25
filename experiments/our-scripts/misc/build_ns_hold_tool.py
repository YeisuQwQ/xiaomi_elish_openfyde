from pathlib import Path
import subprocess as s

# Small static C program:
# - Called with arg "create": unshares CLONE_NEWNS, mounts tmpfs/private mount propagation (private mount so it's isolated), then bind-mounts /proc/self/ns/mnt onto /run/namespaces/mnt_chrome, keeps a child alive holding it OR bind-mounts a /proc/<holder_pid>/ns/mnt!
# Actually mounting /proc/<holder_pid>/ns/mnt onto /run/namespaces/mnt_chrome works persistently as long as holder stays alive!
# And holder process must stay alive and have its mount namespace DIFFERENT from session_manager so guest mounts go into session_manager's namespace!

# Even better and 100% official ChromeOS way:
# How ChromeOS creates /run/namespaces/mnt_chrome:
# chromeos_startup runs `unshare --mount` on a child? Actually chromeos_startup's C++ code does `brillo::MountNamespace`!
# In libbrillo-namespaces we saw `unshare`, `/proc/%d/ns/mnt`, `UnshareAndBindMount`!
# When session_manager starts, session_manager ITSELF creates the Chrome mount namespace and binds it to /run/namespaces/mnt_chrome!
# Why did guest login say "Can't ensure mountpoints" or fail with 479-100 earlier?
# Let's check exact strings in cryptohome-namespace-mounter around "/run/namespaces/mnt_chrome" and "EnsureMountpoints"!

import subprocess as sk
root = Path('/home/yeisu/disk-build-elish/rootfs.ext4')
out = '/tmp/cnm_analyze'
Path(out).unlink(missing_ok=True)
sk.run(['debugfs', '-R', f'dump /usr/sbin/cryptohome-namespace-mounter {out}', str(root)], capture_output=True, check=True)
b = Path(out).read_bytes()
import re
strs = [m.group()[:-1].decode() for m in re.finditer(rb'[ -~]{4,140}\x00', b)]
for st in strs:
    if any(k in st.lower() for k in ('mnt_chrome', 'namespace', 'ensure', 'ephemeral', 'mountpoints', 'nsenter', 'setns', 'other sessions')):
        print('CNM STR:', st)
