from pathlib import Path
import subprocess as s, os, shutil, time

root_img = Path('/home/yeisu/disk-build-elish/rootfs.ext4')
assert root_img.exists(), f'missing base rootfs image {root_img}'

# Unmount any stale loop mount of root_img first (careful not to touch tablet!)
s.run(['bash', '-c', 'for m in $(mount | grep "rootfs.ext4" | awk "{print $3}"); do umount -l $m; done; losetup -D'], check=False, capture_output=True)
s.run(['e2fsck', '-fy', str(root_img)], check=True, timeout=300)

# Mount locally on WSL with -o loop,sync (WSL local file is fast, it's the tablet UFS that stalls, not WSL!)
mnt = Path('/home/yeisu/disk-build-elish/mnt738')
mnt.mkdir(parents=True, exist_ok=True)
for _ in range(5):
    s.run(['umount', '-l', str(mnt)], capture_output=True)
r = s.run(['mount', '-o', 'loop,rw', str(root_img), str(mnt)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr

# 1. Install 7.3.8 uncompressed modules into /lib/modules/7.3.8-elish-arm64+
t0 = time.time()
s.run(['tar', '-xzf', '/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/modules-738-uncompressed.tar.gz', '-C', str(mnt/'lib/modules')], check=True, timeout=300)
print(f'Installed 7.3.8 modules in {time.time()-t0:.1f}s')

# 2. Install overlay configs (WiFi autoload, USB RNDIS + SSH recovery job, clean ui.conf, touch bridge job, chrome_dev.conf)
s.run(['tar', '-xzf', '/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/overlay-configs.tar.gz', '-C', str(mnt)], check=True, timeout=60)

# 3. Fix libgbm.so.1.0.0 symlink! It pointed to libminigbm.so.1.0.0 -> must be our mesa libgbm.so.1.0.0!
# Check files already in rootfs:
usr64 = mnt/'usr/lib64'
print('libgbm files in rootfs before fix:', [p.name for p in usr64.glob('libgbm*')])
# Copy mesa libgbm from build-mesa directory directly from PC filesystem (guaranteed right!)
mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
shutil.copyfile(mb/'src/gbm/libgbm.so.1.0.0', usr64/'libgbm.so.1.0.0')
os.chmod(usr64/'libgbm.so.1.0.0', 0o755)
for sl in ['libgbm.so', 'libgbm.so.1']:
    p = usr64/sl
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('libgbm.so.1.0.0')

shutil.copyfile(mb/'src/gbm/backends/dri/dri_gbm.so', usr64/'gbm/dri_gbm.so')
shutil.copyfile(mb/'src/gbm/backends/dri/dri_gbm.so', mnt/'usr/local/lib/gbm/dri_gbm.so')
os.chmod(usr64/'gbm/dri_gbm.so', 0o755)

shutil.copyfile(mb/'src/gallium/targets/dri/libgallium-25.0.7.so', usr64/'libgallium-25.0.7.so')
os.chmod(usr64/'libgallium-25.0.7.so', 0o755)
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    p = usr64/f'dri/{dso}'
    if p.is_symlink() or p.exists():
        p.unlink()
    p.symlink_to('../libgallium-25.0.7.so')

# Mesa EGL & GLESv2 (ensure they are Mesa 25.0.7, not vendor stub!)
shutil.copyfile(mb/'src/egl/libEGL.so.1.0.0', usr64/'libEGL.so.1.0.0')
shutil.copyfile(mb/'src/mapi/es2api/libGLESv2.so.2.0.0', usr64/'libGLESv2.so.2.0.0')
os.chmod(usr64/'libEGL.so.1.0.0', 0o755)
os.chmod(usr64/'libGLESv2.so.2.0.0', 0o755)
for lib in ['libEGL.so', 'libEGL.so.1']:
    p = usr64/lib
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('libEGL.so.1.0.0')
for lib in ['libGLESv2.so', 'libGLESv2.so.2']:
    p = usr64/lib
    if p.is_symlink() or p.exists(): p.unlink()
    p.symlink_to('libGLESv2.so.2.0.0')

# Verify Mesa GBM is now a regular file and large (~250KB+):
print('libgbm size now:', (usr64/'libgbm.so.1.0.0').stat().st_size)

# 4. Root SSH password elish & sshd config allow root login
import subprocess as sk
hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
lines = (mnt/'etc/shadow').read_text().splitlines()
out = []
for l in lines:
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out.append(l)
(mnt/'etc/shadow').write_text('\n'.join(out) + '\n')
os.chmod(mnt/'etc/shadow', 0o640)

# Copy ssh host keys from fw-work rootfs if not present? ssh-keygen -A runs at boot from our elish-usbnet job, plus /usr/sbin/sshd exists!
print('sshd exists:', (mnt/'usr/sbin/sshd').exists(), (mnt/'usr/bin/ssh-keygen').exists())

# 5. Disable powerd suspend (kernel already has CONFIG_SUSPEND=n so suspend calls return -ENOSYS immediately!)
# Also disable clobber-state:
(mnt/'sbin/clobber-state').write_text('#!/bin/sh\nexit 0\n')
os.chmod(mnt/'sbin/clobber-state', 0o755)

# 6. Ensure /sbin/init is original Upstart binary (not our shell wrapper from earlier!)
# Check file type of sbin/init:
with open(mnt/'sbin/init', 'rb') as f:
    head = f.read(4)
print('/sbin/init header:', head)
if head != b'\x7fELF':
    orig_init = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/build/fw-work/rootfs/sbin/init')
    shutil.copyfile(orig_init, mnt/'sbin/init')
    os.chmod(mnt/'sbin/init', 0o755)
    print('Restored original Upstart /sbin/init!')

# 7. Ensure /etc/fstab mounts root PARTLABEL=linux (no /boot esp mount failure blocking boot; remove esp & persist lines or add nofail):
(mnt/'etc/fstab').write_text('PARTLABEL=linux / ext4 rw,noatime 0 0\n')

# 8. Ensure touch bridge binary is present and executable
print('elish-ts-bridge exists:', (mnt/'usr/sbin/elish-ts-bridge').exists(), (mnt/'usr/sbin/elish-ts-bridge').stat().st_size)

# Copy WiFi firmware to BOTH /lib/firmware and /usr/lib/firmware/ath11k (kernel firmware_loader default path is /lib/firmware/updates /lib/firmware! NOT /usr/lib/firmware! That is WHY WiFi firmware was missing earlier -> direct firmware load failed -> wlan0 MAC 00:00:00:00:00!)
fw_src = Path('/home/yeisu/chromaos-port/xiaomi-elish-linux/firmware/ath11k')
if fw_src.exists():
    # Check contents: QCA6390/amss.bin etc. Must be at /lib/firmware/ath11k/QCA6390/... AND regulatory.db at /lib/firmware/regulatory.db!
    for dest_fw in [mnt/'lib/firmware', mnt/'usr/lib/firmware']:
        dest_fw.mkdir(parents=True, exist_ok=True)
        shutil.copytree(fw_src, dest_fw/'ath11k', dirs_exist_ok=True)
        print(f'Copied ath11k firmware into {dest_fw}/ath11k; files:', [p.relative_to(dest_fw) for p in (dest_fw/'ath11k').rglob('*') if p.is_file()][:12])

# Also find regulatory.db and copy to /lib/firmware/
reg_db = list(Path('/home/yeisu/chromaos-port').glob('**/regulatory.db')) + list(Path('/usr/lib/firmware').glob('regulatory.db'))
print('Found regulatory.db candidates:', reg_db[:5])
for db in reg_db[:1]:
    if db.exists() and db.stat().st_size > 1000:
        shutil.copyfile(db, mnt/'lib/firmware/regulatory.db')
        print('Copied regulatory.db to /lib/firmware/')

# Sync & unmount cleanly
s.run(['sync'], check=True)
s.run(['umount', str(mnt)], check=True)
s.run(['e2fsck', '-fy', str(root_img)], check=True, timeout=300)

# Copy rootfs.ext4 to E: drive via streaming in WSL-> /mnt/e (4GB copy takes ~4 min if raw, or better: run HTTP server INSIDE WSL on Windows-accessible IP so tablet fetches straight from WSL without 4GB E: copy!!)
print('rootfs.ext4 ready in WSL:', root_img.stat().st_size)
