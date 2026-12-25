from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v36')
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

mb = Path('/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa')
vkdir = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/vk-loader-arm64/x/usr/lib/aarch64-linux-gnu')
icd = json.loads((mb/'src/freedreno/vulkan/freedreno_icd.aarch64.json').read_text())
icd['ICD']['library_path'] = '/usr/lib64/libvulkan_freedreno.so'
icd_file = Path('/tmp/icd_v36.json')
icd_file.write_text(json.dumps(icd) + '\n')

ts_bin = Path('/tmp/ts_bridge_auto_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(ts_bin)], check=True)

# Safe reboot: only go to bootloader if arg explicitly contains 'bootloader' or 'fastboot'; otherwise ignore (no accidental internal OS boot)
reboot_c = r'''#include <sys/syscall.h>
#include <unistd.h>
#include <string.h>
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        if (strstr(argv[i], "bootloader") || strstr(argv[i], "fastboot")) {
            syscall(SYS_reboot, 0xfee1dead, 672274793, 0x2c0d0000, "bootloader");
        }
    }
    return 0;
}
'''
Path('/tmp/reboot_safe36.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot_safe36')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot_safe36.c', '-o', str(reboot_bin)], check=True)

# Pre-session init script run BEFORE ui in ui-pre-start:
# 1) Ensure dbus system bus socket exists & has machine-id; start dbus-daemon if not running
# 2) Set wlan0 MAC and enable wpasupplicant+shill? wpasupplicant & shill are started by 'boot-services' if we emit it, OR directly via initctl start
# Let's run them in a background worker launched from ui-pre-start so ui-pre-start returns 0 immediately!
boot_worker = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# Wait briefly for udev to settle wlan0
sleep 3
mkdir -p /var/lib/dbus /run/dbus /run/mojo /run/cryptohome /run/session_manager /run/chrome /var/lib/chronos /run/daemon-store /run/daemon-store-cache /var/log/ui /var/log/chrome /home/.shadow
chmod 1777 /tmp /run/session_manager 2>/dev/null || true
rm -f /var/lib/dbus/machine-id /run/dbus.pid
dbus-uuidgen --ensure 2>/dev/null || true

# Mount cgroup filesystems needed by ui.conf tmpfiles
mount -t cgroup -o cpu cpu /sys/fs/cgroup/cpu 2>/dev/null || true
mount -t cgroup -o freezer freezer /sys/fs/cgroup/freezer 2>/dev/null || true

# Run ui-pre-start logic is already done by ui.conf's pre-start.

# Start D-Bus system bus if missing
if [ ! -S /run/dbus/system_bus_socket ]; then
  dbus-daemon --system --fork >/dev/null 2>&1 || true
  sleep 2
fi

# Start mojo_service_manager so Chrome does not crash on missing socket
if ! pgrep -x mojo_service_manager >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
  sleep 2
fi

# Native WiFi bring-up:
# Ensure valid MAC on wlan0 (use a small loop in case driver resets it)
for k in 1 2 3 4 5; do
  mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
  if [ "$mac" = "00:00:00:00:00:00" ] || [ -z "$mac" ]; then
    ip link set wlan0 down 2>/dev/null || true
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true
  fi
  sleep 1
done
# Also set WPASUPPLICANT enabled via shill once it's running
initctl start wpasupplicant >/dev/null 2>&1 || true
sleep 2
initctl start shill >/dev/null 2>&1 || true
# Enable wifi in shill after start (use correct Manager path introspection or just let shill default wifi=true)
# Re-assert usb0 IP after shill starts
ip link set usb0 up 2>/dev/null || true
ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

# Background keep-alive for brightness and usb0 IP (never restarts shill!)
(
  for i in $(seq 1 300); do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    if [ "$i" -gt 6 ] && [ "$i" -lt 30 ]; then
      initctl stop powerd 2>/dev/null || true
    fi
    sleep 2
  done
) >/dev/null 2>&1 &
'''
Path('/tmp/elish-ramos-boot-worker.sh').write_text(boot_worker)

# Touch bridge upstart job: start on boot-services so bridge exists before ui starts
# Bridge auto-creates uinput device and udev rule with ID_INPUT_TOUCHSCREEN=1 so Chrome auto-matches it!
ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on starting boot-services
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts_job36.conf').write_text(ts_job)

# Emit 'boot-services' when pre-startup finishes so udev, wpasupplicant, shill, elish-ts-bridge start automatically, and run our worker!
# Create a small job that triggers on started udev (or starts on starting boot-services)
boot_worker_job = '''description "RAM platform network and service bringup"
author "elish"
start on started boot-services
task
exec /sbin/elish-ramos-boot-worker.sh
'''
Path('/tmp/boot-worker-job.conf').write_text(boot_worker_job)

# startup.conf: emit startup so pre-startup & startup chain runs, and emit boot-services so network/touch jobs run.
# Keep chromeos_startup OUT of the blocking path (we know its /var check aborts on RAM root); instead we create all runtime dirs via boot-worker and emit boot-services.
startup_conf = '''description "RAM startup sequence"
author "elish"
oom score never
start on startup
task
script
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  /usr/bin/systemd-tmpfiles --create --remove --boot --prefix /dev --prefix /run 2>/dev/null || true
  initctl emit boot-services 2>/dev/null || true
end script
'''
Path('/tmp/startup36.conf').write_text(startup_conf)

# ui.conf: original, minus the empty CHROME_COMMAND_FLAG expansion which causes session_manager optional crash!
s.run(['debugfs', '-R', f'dump /etc/init/ui.conf /tmp/ui36_orig.conf', str(root)], check=True, capture_output=True)
u = Path('/tmp/ui36_orig.conf').read_text()
u = u.replace('  "${CHROME_COMMAND_FLAG}" \\\n', '')
# Also make ui.conf start when boot-services is started so native ui starts via Upstart (with full env & tmpfiles) instead of manual!
Path('/tmp/ui36.conf').write_text(u)
print('ui.conf contains CHROME_COMMAND_FLAG arg?', '"${CHROME_COMMAND_FLAG}"' in u)

# Also set backgrond worker to ensure ui is started via initctl if it wasn't started by native event (in case cgroups/lockbox-cache conditions didn't fire)
boot_worker_extra = '''
# Ensure ui starts via Upstart once dbus & powerd are up
sleep 4
if ! pgrep -x session_manager >/dev/null 2>&1; then
  initctl start powerd >/dev/null 2>&1 || true
  initctl start cryptohomed >/dev/null 2>&1 || true
  sleep 2
  pkill -9 frecon 2>/dev/null || true
  initctl start ui >/dev/null 2>&1 || true
fi
'''
Path('/tmp/elish-ramos-boot-worker.sh').write_text(boot_worker + boot_worker_extra)

conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev36.conf').write_text(conf)

# Root SSH password (elish) + pubkey
hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow36_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow36_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow36_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak36').write_text(pub + '\n')
Path('/tmp/sshd36.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev36.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts_job36.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/sbin/elish-ramos-boot-worker.sh', Path('/tmp/elish-ramos-boot-worker.sh'), 0o100755),
    ('/etc/init/elish-ramos-boot-worker.conf', Path('/tmp/boot-worker-job.conf'), 0o100644),
    ('/etc/init/startup.conf', Path('/tmp/startup36.conf'), 0o100644),
    ('/etc/init/ui.conf', Path('/tmp/ui36.conf'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow36_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak36'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak36'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd36.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers36'), 0o100440),
]
Path('/tmp/sudoers36').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d', 'mkdir /var/lib/dbus']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

clobber_noop = Path('/tmp/noop_clobber36.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += [f'rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

# Also make ui-post-stop non-blocking in rootfs so restarting ui never hangs!
noop_poststop = Path('/tmp/noop_uipoststop.sh')
noop_poststop.write_text('#!/bin/sh\nexit 0\n')
cmds += ['rm /usr/share/cros/init/ui-post-stop', f'write {noop_poststop} /usr/share/cros/init/ui-post-stop', 'set_inode_field /usr/share/cros/init/ui-post-stop mode 0100755']

sf = Path('/tmp/dbg-v36.cmds')
sf.write_text('\n'.join(cmds) + '\n')
r = s.run(['debugfs', '-w', '-f', str(sf), str(root)], capture_output=True, text=True, timeout=900)
errs = [l for l in r.stdout.splitlines() if l.startswith('do_write_internal') or 'Could not allocate' in l]
assert not errs, errs[:5]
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
print('gz v36 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v36 DELIVERY READY')
