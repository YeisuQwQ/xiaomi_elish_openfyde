from pathlib import Path
import subprocess as s
import hashlib, gzip, os

root = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4')
disk = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/ram-fydeos-gpt.raw')

# Generate sha512 password hash for 'elish'
hp = '$6$elisalt$T7sRJlKOjFbed7E14OLLsHNUlWk3rqyGpm3rVlsLplp4B6uzjEWamAKxIuXw2WHLgo5BeG3Kcn8Mo3F644Q9b1'

# Dump /etc/shadow and /etc/passwd and modify via debugfs
s.run(['debugfs', '-R', f'dump /etc/shadow /tmp/shadow_orig', str(root)], check=True, capture_output=True)
shadow = Path('/tmp/shadow_orig').read_text().splitlines()
out_sh = []
for l in shadow:
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow_new').write_text('\n'.join(out_sh) + '\n')

# Authorized keys in BOTH /root/.ssh and /etc/ssh
import subprocess as sk
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak33').write_text(pub + '\n')
Path('/tmp/sshd_extra.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys .ssh/authorized_keys /etc/ssh/authorized_keys\n')

cmds = [
    'rm /etc/shadow', 'write /tmp/shadow_new /etc/shadow', 'set_inode_field /etc/shadow mode 0100640',
    'mkdir /root/.ssh', 'rm /root/.ssh/authorized_keys', 'write /tmp/ak33 /root/.ssh/authorized_keys',
    'set_inode_field /root/.ssh/authorized_keys mode 0100600', 'set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755',
    'rm /etc/ssh/authorized_keys', 'write /tmp/ak33 /etc/ssh/authorized_keys', 'set_inode_field /etc/ssh/authorized_keys mode 0100644',
    'mkdir /etc/ssh/sshd_config.d', 'rm /etc/ssh/sshd_config.d/99-elish.conf', 'write /tmp/sshd_extra.conf /etc/ssh/sshd_config.d/99-elish.conf',
    'set_inode_field /etc/ssh/sshd_config.d/99-elish.conf mode 0100644'
]
Path('/tmp/dbg-v33.cmds').write_text('\n'.join(cmds) + '\n')
s.run(['debugfs', '-w', '-f', '/tmp/dbg-v33.cmds', str(root)], check=True, capture_output=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

with disk.open('r+b') as out:
    out.seek(528384 * 512)
    with root.open('rb') as inp:
        while True:
            b = inp.read(16*1024*1024)
            if not b:
                break
            out.write(b)
    out.flush()
    os.fsync(out.fileno())

tmp_gz = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/serve-update.gz')
if tmp_gz.exists():
    tmp_gz.unlink()
with tmp_gz.open('wb') as out:
    with gzip.GzipFile(filename='', mode='wb', fileobj=out, compresslevel=3, mtime=0) as g:
        with disk.open('rb') as f:
            while True:
                b = f.read(16*1024*1024)
                if not b:
                    break
                g.write(b)
hd = hashlib.sha256(disk.read_bytes()).hexdigest()
hm = hashlib.sha256()
tot = 0
with gzip.open(tmp_gz, 'rb') as g:
    while True:
        b = g.read(16*1024*1024)
        if not b:
            break
        hm.update(b)
        tot += len(b)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('v33 (with working root SSH pass=elish + pubkey) READY')
