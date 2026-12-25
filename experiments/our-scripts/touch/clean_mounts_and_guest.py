import paramiko
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# 1. Clean ALL leftover tmpfs/bind mounts under /home/user, /home/root, /home/chronos/u-* and /home/chronos/user
umount -l /home/chronos/user 2>/dev/null || true
for d in /home/chronos/u-* /home/user/* /home/root/*; do
  [ -e "$d" ] && umount -l "$d" 2>/dev/null || true
done
umount -l /run/daemon-store 2>/dev/null || true

# 2. Clean /run/cryptohome/ephemeral_mount leftover dirs
ls -la /run/cryptohome /run/cryptohome/ephemeral_mount
mount | grep -E "chronos|ephemeral_mount" || echo "No leftover mounts under home/cryptohome!"

# 3. Restore pristine original mounter binary (no wrapper at all!)
cp -f /usr/sbin/cryptohome-namespace-mounter.orig2 /usr/sbin/cryptohome-namespace-mounter.real
mv -f /usr/sbin/cryptohome-namespace-mounter.orig2 /usr/sbin/cryptohome-namespace-mounter
chmod 755 /usr/sbin/cryptohome-namespace-mounter
head -c 4 /usr/sbin/cryptohome-namespace-mounter | cat -v; echo ""

# 4. Create proper mount namespace target /run/namespaces/mnt_chrome via unshare
# Use a tiny python/perl helper or util-linux unshare if available to create persistent ns bind at /run/namespaces/mnt_chrome
which unshare 2>/dev/null
python3 - <<'EOF'
import ctypes, os
libc = ctypes.CDLL(None, use_errno=True)
CLONE_NEWNS = 0x00020000
if libc.unshare(CLONE_NEWNS) != 0:
    print('unshare failed', ctypes.get_errno())
# mount propagation private so changes don't leak, and bind self mount namespace file onto /run/namespaces/mnt_chrome
os.system('mount --make-rprivate /')
os.system('touch /run/namespaces/mnt_chrome_file_tmp && rm -f /run/namespaces/mnt_chrome && touch /run/namespaces/mnt_chrome')
ret = libc.mount(f'/proc/{os.getpid()}/ns/mnt'.encode(), b'/run/namespaces/mnt_chrome', None, 0x1000, None) # MS_BIND = 4096
print('bind ns file rc=', ret, 'errno=', ctypes.get_errno())
# keep process alive briefly? No, bind mount of /proc/self/ns/mnt stays valid as long as namespace has refcount from mount itself!
EOF
ls -la /run/namespaces/mnt_chrome
mount | grep mnt_chrome

# 5. Restart cryptohomed cleanly with original parameters (logging stderr)
initctl stop cryptohomed 2>/dev/null || true
pkill -9 cryptohomed 2>/dev/null || true
sleep 1
initctl start cryptohomed 2>&1 || true
sleep 5
ps -eo pid,args | grep cryptohomed | grep -v grep | head -n 2
'''
_, so, _ = c.exec_command(cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'))
c.close()
