from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
# Clean up any leftover loop mounts before rebuilding
s.run(['umount', '-l', str(m)] if False else ['true'], check=False)
for _ in range(5):
    r_um = s.run(['umount', '-l', str(d)], capture_output=True, text=True)
    break
m_pre = Path('/tmp/edit-root-v28')
for _ in range(5):
    s.run(['umount', '-l', str(m_pre)], capture_output=True)
root_tmp = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4')
r_ls = s.run(['losetup', '-j', str(root_tmp)], capture_output=True, text=True)
for line in r_ls.stdout.splitlines():
    if ':' in line:
        loopdev = line.split(':')[0].strip()
        s.run(['losetup', '-d', loopdev], capture_output=True)

root = d/'rootfs.ext4'
disk = d/'ram-fydeos-gpt.raw'
base = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-verbose-6k7w954_/instrumented-rootfs.img')

# Rebuild rootfs.ext4 from clean base to guarantee zero corruption from online edits
shutil.copyfile(base, root)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)
s.run(['tune2fs', '-O', '^orphan_file', str(root)], check=True, timeout=120)

# Extract clean original cryptohomed.conf and ui.conf from current rootfs to inspect backup
m = Path('/tmp/edit-root-v28')
m.mkdir(parents=True, exist_ok=True)

# Preserve our libgbm/GL fixes by copying from backup? Better: write fresh from build-mesa (already fixed with 0x5505)
mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
vkdir = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/vk-loader-arm64/x/usr/lib/aarch64-linux-gnu')
import json
icd = json.loads((mb/'src/freedreno/vulkan/freedreno_icd.aarch64.json').read_text())
icd['ICD']['library_path'] = '/usr/lib64/libvulkan_freedreno.so'
icd_file = Path('/tmp/icd_clean.json')
icd_file.write_text(json.dumps(icd) + '\n')

# Static touch bridge (compiled at /tmp/ts_bridge_auto_static from build_v27)
ts_bin = Path('/tmp/ts_bridge_auto_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(ts_bin)], check=True)
assert ts_bin.exists() and ts_bin.stat().st_size > 100000

# Static reboot to fastboot helper + replace /sbin/reboot with it so no run ever enters internal disk
reboot_src = Path('/mnt/e/AI2/tmp/reboot_to_fb.c').read_bytes()
reboot_bin = Path('/tmp/reboot_fb_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/reboot_to_fb.c', '-o', str(reboot_bin)], check=True)

# Pre-session init script: sets up cryptohome mount directories + labels so guest vault succeeds natively
prep_script = '''#!/bin/sh
# Prepare mount namespace targets and cryptohome directories with proper permissions
mkdir -p /run/namespaces /run/cryptohome /run/daemon-store /run/daemon-store-cache /var/lib/chronos /var/log/ui /var/log/chrome /home/chronos/user /home/.shadow
# If /run/namespaces/mnt_chrome exists as a file, replace with directory
if [ -e /run/namespaces/mnt_chrome ] && [ ! -d /run/namespaces/mnt_chrome ]; then
  rm -f /run/namespaces/mnt_chrome
fi
mkdir -p /run/namespaces/mnt_chrome /run/cryptohome/ephemeral_mount
chmod 0755 /run/namespaces /run/namespaces/mnt_chrome /run/cryptohome /run/cryptohome/ephemeral_mount /run/daemon-store /run/daemon-store-cache /var/lib/chronos
chmod 1777 /tmp /var/tmp 2>/dev/null || true
mount --make-rshared / 2>/dev/null || true
mount --make-rshared /run 2>/dev/null || true
if command -v restorecon >/dev/null 2>&1; then
  restorecon -RF /run/namespaces /run/cryptohome /var/lib/chronos >/dev/null 2>&1 || true
fi
exit 0
'''
Path('/tmp/ramos-prep-dirs.sh').write_text(prep_script)

# Upstart job for dir prep (task, exits immediately -> OK)
prep_job = '''description "Prepare cryptohome mount points"
author "elish"
start on stopped pre-startup
task
exec /sbin/ramos-prep-dirs.sh
'''

ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on started ui
respawn
exec /usr/sbin/elish-ts-bridge
'''

# Keep stock startup.conf from base? Base's startup.conf runs chromeos_startup (TPM check reboot). Keep our non-TPM startup!
startup_conf = 'description "startup"\nauthor "elish"\noom score never\nstart on stopped pre-startup\nexec /sbin/ramos-prep-dirs.sh\n'
noop = '#!/bin/sh\nexit 0\n'
Path('/tmp/noop.sh').write_text(noop)

# ui override: start on starting boot-services so ui comes up fast; kill frecon before ui pre-start via ui-pre-start
# We will append frecon kill cleanly to original ui-pre-start below.

# Disable powerd dimming by making powerd a harmless sleep infinity service? Simpler: override powerd.conf to exit 0 task? Use /sbin/powerd wrapper? Cleaner: ui.conf post-start sets backlight max and stops powerd.
# Write chrome_dev.conf clean
conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api', '--oobe-skip-network-setup-for-testing',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
cf = Path('/tmp/chrome_dev_clean.conf')
cf.write_text(conf)

# Dirs in ext4
dirs_cmd = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri']

files = [
    ('/usr/lib64/libgbm.so.1.0.0', mb/'src/gbm/libgbm.so.1.0.0', 0o100755),
    ('/usr/local/lib/gbm/dri_gbm.so', mb/'src/gbm/backends/dri/dri_gbm.so', 0o100755),
    ('/usr/lib64/gbm/dri_gbm.so', mb/'src/gbm/backends/dri/dri_gbm.so', 0o100755),
    ('/usr/lib64/libgallium-25.0.7.so', mb/'src/gallium/targets/dri/libgallium-25.0.7.so', 0o100755),
    ('/usr/lib64/libvulkan_freedreno.so', mb/'src/freedreno/vulkan/libvulkan_freedreno.so', 0o100755),
    ('/usr/lib64/libvulkan.so.1', vkdir/'libvulkan.so.1.4.309', 0o100755),
    ('/usr/lib64/libEGL.so.1.0.0', mb/'src/egl/libEGL.so.1.0.0', 0o100755),
    ('/usr/lib64/libGLESv2.so.2.0.0', mb/'src/mapi/es2api/libGLESv2.so.2.0.0', 0o100755),
    ('/usr/share/vulkan/icd.d/freedreno_icd.aarch64.json', icd_file, 0o100644),
    ('/etc/chrome_dev.conf', cf, 0o100644),
    ('/etc/init/startup.conf', Path('/tmp/startup-clean.conf'), 0o100644),
    ('/etc/init/startup.override', Path('/tmp/startup-override-clean'), 0o100644),
    ('/etc/init/ui.override', Path('/tmp/ui-override-clean'), 0o100644),
    ('/sbin/ramos-prep-dirs.sh', Path('/tmp/ramos-prep-dirs.sh'), 0o100755),
    ('/etc/init/ramos-prep-dirs.conf', Path('/tmp/ramos-prep-dirs-job.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts-bridge-job.conf'), 0o100644),
    ('/sbin/clobber-state', Path('/tmp/noop.sh'), 0o100755),
    ('/sbin/reboot', reboot_bin, 0o100755),
]
Path('/tmp/startup-clean.conf').write_text(startup_conf)
Path('/tmp/startup-override-clean').write_text('console output\n')
Path('/tmp/ui-override-clean').write_text('start on starting boot-services\nconsole output\n')
Path('/tmp/ramos-prep-dirs-job.conf').write_text(prep_job)
Path('/tmp/ts-bridge-job.conf').write_text(ts_job)

cmds = list(dirs_cmd)
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
# Repoint libgbm.so.1 and libgbm.so symlinks to Mesa libgbm
for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

# Also install SSH root key + sudoers
# Extract accurate public key directly from private key
import subprocess as sk
pub_txt = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak_root').write_text(pub_txt + '\n')
cmds += ['mkdir /root/.ssh', 'rm /root/.ssh/authorized_keys', 'write /tmp/ak_root /root/.ssh/authorized_keys',
         'set_inode_field /root/.ssh/authorized_keys mode 0100600', 'set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040750']
# Also allow root login & pubkey in sshd_config
cmds += ['rm /etc/ssh/sshd_config.d/99-elish-root.conf']
Path('/tmp/sshd-elish.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys\n')
cmds += ['mkdir /etc/ssh/sshd_config.d', 'write /tmp/sshd-elish.conf /etc/ssh/sshd_config.d/99-elish-root.conf',
         'set_inode_field /etc/ssh/sshd_config.d/99-elish-root.conf mode 0100644']
Path('/tmp/sudoers_elish').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')
cmds += ['rm /etc/sudoers.d/99-elish-root', 'write /tmp/sudoers_elish /etc/sudoers.d/99-elish-root', 'set_inode_field /etc/sudoers.d/99-elish-root mode 0100440']

sf = Path('/tmp/dbg-v28.cmds')
sf.write_text('\n'.join(cmds) + '\n')
r = s.run(['debugfs', '-w', '-f', str(sf), str(root)], capture_output=True, text=True, timeout=900)
errs = [l for l in r.stdout.splitlines() if l.startswith('do_write_internal') or 'Could not allocate' in l]
assert not errs, errs[:5]
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Mount rw to edit ui-pre-start (kill frecon + set backlight max) and install SSH keys to unencrypted/state dirs
r = s.run(['mount', '-o', 'rw,loop', str(root), str(m)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0
pre = m/'usr/share/cros/init/ui-pre-start'
txt = pre.read_text(errors='replace')
if 'killall -9 frecon' not in txt and 'pkill -9 frecon' not in txt:
    txt = txt.replace('#!/bin/sh\n', '#!/bin/sh\n/sbin/initctl stop boot-splash 2>/dev/null || true\npkill -9 frecon 2>/dev/null || true\necho 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true\nsleep 1\n', 1)
    pre.write_text(txt)
os.chmod(pre, 0o755)

# Add a small post-start to ui via ui.override? Keep simple.
(m/'run/crash_reporter/crashpad_ready').mkdir(parents=True, exist_ok=True)
s.run(['sync'], check=True)
for _ in range(5):
    s.run(['umount', '-l', str(m)], check=False)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Update STATE partition clean
st = d/'state.ext4'
if st.exists():
    s.run(['tune2fs', '-O', '^orphan_file,^has_journal', '-c', '-1', '-i', '0', str(st)], check=True)
    s.run(['e2fsck', '-fy', str(st)], check=True, timeout=120)

with disk.open('r+b') as out:
    for src, off in [(st, 2048*512), (root, 528384*512)]:
        if src.exists():
            out.seek(off)
            with src.open('rb') as inp:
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
print('gz v28 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v28 STABLE READY')
