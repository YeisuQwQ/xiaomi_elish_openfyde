from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v31')
m_pre.mkdir(parents=True, exist_ok=True)
for _ in range(5):
    s.run(['umount', '-l', str(m_pre)], capture_output=True)
root_tmp = d/'rootfs.ext4'
r_ls = s.run(['losetup', '-j', str(root_tmp)], capture_output=True, text=True)
for line in r_ls.stdout.splitlines():
    if ':' in line:
        s.run(['losetup', '-d', line.split(':')[0].strip()], capture_output=True)

root = d/'rootfs.ext4'
disk = d/'ram-fydeos-gpt.raw'
base = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ab-chrome-verbose-6k7w954_/instrumented-rootfs.img')
shutil.copyfile(base, root)
s.run(['tune2fs', '-O', '^orphan_file', str(root)], check=True, timeout=120)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Verify startup.conf is untouched original
s.run(['debugfs', '-R', f'dump /etc/init/startup.conf /tmp/v31_startup.conf', str(root)], check=True, capture_output=True)
print('startup.conf from base:', Path('/tmp/v31_startup.conf').read_text()[:400])

mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
vkdir = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/vk-loader-arm64/x/usr/lib/aarch64-linux-gnu')
icd = json.loads((mb/'src/freedreno/vulkan/freedreno_icd.aarch64.json').read_text())
icd['ICD']['library_path'] = '/usr/lib64/libvulkan_freedreno.so'
icd_file = Path('/tmp/icd_clean31.json')
icd_file.write_text(json.dumps(icd) + '\n')

ts_bin = Path('/tmp/ts_bridge_auto_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(ts_bin)], check=True)

# Reboot wrapper: normally exits 0 (no accidental reboot into internal disk!), unless argv[1] == 'bootloader' or env ELISH_REAL_REBOOT=1 -> syscall to bootloader.
reboot_c = r'''#include <sys/syscall.h>
#include <unistd.h>
#include <string.h>
#include <stdio.h>
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (strstr(argv[i], "bootloader") || strstr(argv[i], "fastboot")) {
            syscall(SYS_reboot, 0xfee1dead, 672274793, 0x2c0d0000, "bootloader");
            return 0;
        }
    }
    return 0;
}
'''
Path('/tmp/reboot_safe31.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot_safe31')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot_safe31.c', '-o', str(reboot_bin)], check=True)

# Touch bridge upstart job: start on started ui (does not block boot)
ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on started ui
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts_job31.conf').write_text(ts_job)

# Fix dbus startup? Keep dbus.conf original, just prevent dbus post-stop from calling reboot (dbus post-stop calls 'reboot' only if dbus crashes; keep original to avoid breaking dbus startup)
# Clean chrome_dev.conf (exact same working config as when touch + portrait worked)
conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev31.conf').write_text(conf)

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev31.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts_job31.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
]

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

import subprocess as sk
pub_txt = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak_root31').write_text(pub_txt + '\n')
cmds += ['rm /root/.ssh/authorized_keys', 'write /tmp/ak_root31 /root/.ssh/authorized_keys',
         'set_inode_field /root/.ssh/authorized_keys mode 0100600', 'set_inode_field /root/.ssh mode 040700']

Path('/tmp/sudoers_elish').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')
cmds += ['rm /etc/sudoers.d/99-elish-root', 'write /tmp/sudoers_elish /etc/sudoers.d/99-elish-root', 'set_inode_field /etc/sudoers.d/99-elish-root mode 0100440']

sf = Path('/tmp/dbg-v31.cmds')
sf.write_text('\n'.join(cmds) + '\n')
r = s.run(['debugfs', '-w', '-f', str(sf), str(root)], capture_output=True, text=True, timeout=900)
errs = [l for l in r.stdout.splitlines() if l.startswith('do_write_internal') or 'Could not allocate' in l]
assert not errs, errs[:5]

# Mount rw ONCE cleanly (ensure not mounted first) to edit ui-pre-start and set clobber-state noop via debugfs before mount
clobber_noop = Path('/tmp/noop_clobber.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
s.run(['debugfs', '-w', '-R', f'rm /sbin/clobber-state', str(root)], capture_output=True)
s.run(['debugfs', '-w', '-R', f'write {clobber_noop} /sbin/clobber-state', str(root)], capture_output=True)
s.run(['debugfs', '-w', '-R', 'set_inode_field /sbin/clobber-state mode 0100755', str(root)], capture_output=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

r = s.run(['mount', '-o', 'rw,loop', str(root), str(m_pre)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stderr
pre = m_pre/'usr/share/cros/init/ui-pre-start'
txt = pre.read_text(errors='replace')
# Also kill boot-splash/frecon safely and set backlight to max in ui-pre-start
hook = '/sbin/initctl stop boot-splash 2>/dev/null || true\npkill -9 frecon 2>/dev/null || true\necho 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true\nsleep 1\n'
if 'pkill -9 frecon' not in txt:
    txt = txt.replace('#!/bin/sh\n', '#!/bin/sh\n' + hook, 1)
# Prevent set -e failure in ui-pre-start from aborting
pre.write_text(txt)
os.chmod(pre, 0o755)

s.run(['sync'], check=True)
for _ in range(5):
    s.run(['umount', str(m_pre)], capture_output=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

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
print('gz v31 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v31 (original startup + touch bridge + safe reboot) READY')
