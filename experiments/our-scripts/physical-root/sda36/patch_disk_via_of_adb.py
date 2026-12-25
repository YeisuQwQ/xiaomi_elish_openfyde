import subprocess, time

adb = r'platform-tools\adb.exe'

def adb_cmd(args, timeout=30):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL'] + args, capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

def sh(cmd):
    rc, out, err = adb_cmd(['shell', cmd], timeout=40)
    return out + err

# Mount sda36 read-write
print(sh('mount -o rw /dev/block/sda36 /tmp/linux_p 2>/dev/null || mount -o rw,remount /tmp/linux_p; mount | grep linux_p'))

# Push Mesa GBM, dri_gbm, gallium, EGL, GLESv2 from E: drive directly to tablet disk partition via adb push!
mb = r'E:\AI2\tmp'  # Need access to build-mesa files: they are in WSL! Check WSL UNC paths via Windows os.path.exists
import os, shutil
wsl_mb = r'\\wsl.localhost\Debian\home\yeisu\chromaos-port\gpu-usermode-r150\build-mesa'
stage = r'E:\AI2\tmp\mesa_push_738'
os.makedirs(stage, exist_ok=True)

libs = [
    ('src/gbm/libgbm.so.1.0.0', 'libgbm.so.1.0.0', '/usr/lib64/libgbm.so.1.0.0'),
    ('src/gbm/backends/dri/dri_gbm.so', 'dri_gbm.so', '/usr/lib64/gbm/dri_gbm.so'),
    ('src/gallium/targets/dri/libgallium-25.0.7.so', 'libgallium-25.0.7.so', '/usr/lib64/libgallium-25.0.7.so'),
    ('src/egl/libEGL.so.1.0.0', 'libEGL.so.1.0.0', '/usr/lib64/libEGL.so.1.0.0'),
    ('src/mapi/es2api/libGLESv2.so.2.0.0', 'libGLESv2.so.2.0.0', '/usr/lib64/libGLESv2.so.2.0.0'),
]
sh('mount -o rw /dev/block/sda36 /tmp/linux_p 2>/dev/null || true')
for rel, local_name, dst in libs:
    dst_p = '/tmp/linux_p' + dst
    src_local = os.path.join(stage, local_name)
    shutil.copyfile(os.path.join(wsl_mb, rel.replace('/', '\\')), src_local)
    rc, out, err = adb_cmd(['push', src_local, dst_p], timeout=60)
    print(f'Pushed {local_name} -> {dst}: rc={rc} {out.strip()} {err.strip()[:200]}')
    sh(f'chmod 755 {dst}')

# Fix symlinks cleanly
sh('ln -sf libgbm.so.1.0.0 /tmp/linux_p/usr/lib64/libgbm.so.1; ln -sf libgbm.so.1.0.0 /tmp/linux_p/usr/lib64/libgbm.so')
sh('ln -sf libEGL.so.1.0.0 /tmp/linux_p/usr/lib64/libEGL.so.1; ln -sf libEGL.so.1.0.0 /tmp/linux_p/usr/lib64/libEGL.so')
sh('ln -sf libGLESv2.so.2.0.0 /tmp/linux_p/usr/lib64/libGLESv2.so.2; ln -sf libGLESv2.so.2.0.0 /tmp/linux_p/usr/lib64/libGLESv2.so')
sh('mkdir -p /tmp/linux_p/usr/local/lib/gbm /tmp/linux_p/usr/lib64/dri; cp -f /tmp/linux_p/usr/lib64/gbm/dri_gbm.so /tmp/linux_p/usr/local/lib/gbm/dri_gbm.so')
sh('for f in swrast_dri.so kms_swrast_dri.so svga_dri.so virgl_dri.so msm_dri.so; do ln -sf ../libgallium-25.0.7.so /tmp/linux_p/usr/lib64/dri/$f; done')

# Also push touch bridge static binary into physical rootfs
sh('mkdir -p /tmp/linux_p/usr/local/sbin')
adb_cmd(['push', r'E:\AI2\tmp\elish-r150-cable\ufs-modules-738\elish-rndis-up', '/tmp/linux_p/usr/local/sbin/elish-rndis-up'])
sh('chmod 755 /tmp/linux_p/usr/local/sbin/elish-rndis-up')
# Also set root password to elish in physical rootfs shadow!
sh("python3 -c \"import crypt\" 2>/dev/null || true")
# Use pre-computed SHA-512 hash for password 'elish' computed offline below:
sh("sed -i 's|^root:[^:]*:|root:" + "HASH_PLACEHOLDER" + ":|' /tmp/linux_p/etc/shadow 2>/dev/null || true")

# Make sure elish-ts-bridge is present (it was in /usr/sbin/elish-ts-bridge)
print(sh('ls -la /tmp/linux_p/usr/sbin/elish-ts-bridge /tmp/linux_p/usr/lib64/libgbm.so.1.0.0 /tmp/linux_p/usr/lib64/gbm/dri_gbm.so'))

# Clean cryptohomed state & home dirs so guest login starts fresh on physical disk:
sh('mkdir -p /tmp/linux_p/home/.shadow /tmp/linux_p/home/chronos /tmp/linux_p/home/user /tmp/linux_p/home/root /tmp/linux_p/var/lib/shill /tmp/linux_p/run/session_manager /tmp/linux_p/run/namespaces')
# Precompute SHA512 crypt hash of 'elish' via WSL openssl
import subprocess as sk
hp = sk.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
sh(f"sed -i 's|^root:[^:]*:|root:{hp}:|' /tmp/linux_p/etc/shadow")

sh('sync; umount /tmp/linux_p; echo UNMOUNTED_OK')
