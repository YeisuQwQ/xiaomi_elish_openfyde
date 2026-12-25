from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v37')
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
icd_file = Path('/tmp/icd_v37.json')
icd_file.write_text(json.dumps(icd) + '\n')

ts_bin = Path('/tmp/ts_bridge_auto_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(ts_bin)], check=True)

# Safe reboot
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
Path('/tmp/reboot_safe37.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot_safe37')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot_safe37.c', '-o', str(reboot_bin)], check=True)

# ONE SINGLE ORCHESTRATOR SCRIPT run at startup that handles EVERYTHING in exact verified order!
# Verified facts:
# - dbus-daemon --system --fork works if /var/lib/dbus exists and machine-id generated.
# - Running chromeos_startup (even with nonzero exit at mount_var) creates /run/session_manager config files required by session_manager (chrome_setup.has_value()).
# - Running session_manager standalone WITHOUT running chromeos_startup threw bad_optional_access (chrome_setup.has_value())!
#   Because chromeos_startup writes /run/chromeos-config /etc/lsb-release or /mnt/stateful_partition/.chromeos-setup? Let's check what file it creates!
#   Actually, earlier test: run chromeos_startup -> start ui via `initctl start ui` WORKED and showed desktop!
#   Why did standalone fail after running chromeos_startup? Because we also ran `initctl stop powerd` and removed things? No: standalone failed BEFORE chromeos_startup run too, then AFTER chromeos_startup `initctl start ui` worked!
#   The difference between `initctl start ui` and manual session_manager: ui.conf runs `tmpfiles` stanza (`tmpfiles /usr/lib/tmpfiles.d/chromeos.conf`) and `pre-start` + passes `--login-manager`? No, chrome_setup comes from /usr/lib/tmpfiles.d/chromeos.conf or /run/chromeos-config!
#   To be 100% safe: USE NATIVE `initctl start ui` after running chromeos_startup & starting dbus! That exact sequence was proven twice!

orchestrator = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin

# 1. Set wlan0 MAC BEFORE wpasupplicant/shill touch it
ip link set wlan0 down 2>/dev/null || true
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# 2. Prepare dbus machine-id and runtime dirs
mkdir -p /var/lib/dbus /run/dbus /run/mojo /run/cryptohome /run/session_manager /run/chrome /var/lib/chronos /var/log/ui /var/log/chrome /run/wpa_supplicant
chown wpa:wpa /run/wpa_supplicant 2>/dev/null || true
chmod 0755 /run/session_manager
chmod 1777 /tmp
rm -f /var/lib/dbus/machine-id /run/dbus.pid
dbus-uuidgen --ensure 2>/dev/null || true

# 3. Run original chromeos_startup to create required runtime configs (ignore its final exit status)
TERM=xterm timeout 30 chromeos_startup --verbosity=1 --encrypted_stateful > /run/chromeos_startup.log 2>&1 || true

# Re-apply wlan0 MAC after chromeos_startup in case interfaces got bounced
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# 4. Ensure D-Bus system bus running
if [ ! -S /run/dbus/system_bus_socket ]; then
  dbus-daemon --system --fork >/dev/null 2>&1 || true
  sleep 2
fi
# Tell Upstart to connect to D-Bus (like dbus.conf post-start does)
kill -USR1 1 2>/dev/null || true

# 5. Start mojo_service_manager so Chrome finds service_manager.sock
if ! pgrep -x mojo_service_manager >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
  sleep 2
fi

# 6. Ensure wpasupplicant and shill are cleanly started with valid MAC & running D-Bus
# Keep usb0 debug link UP! Start keepalive BEFORE starting shill.
setsid sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  for i in $(seq 1 900); do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    sleep 1
  done
' >/dev/null 2>&1 </dev/null &

# Start wpasupplicant directly with D-Bus and known env so shill connects via D-Bus reliably:
setsid sh -c '
  export OPENSSL_CONF=/etc/ssl/openssl.cnf.compat
  exec /usr/sbin/wpa_supplicant -u -s -O/run/wpa_supplicant
' >/tmp/wpa_native.log 2>&1 </dev/null &
sleep 3

# Start shill directly using exact command from shill.sh (with valid wlan0 MAC now!)
if ! pgrep -x shill >/dev/null 2>&1; then
  sh /usr/share/cros/init/shill.sh >/dev/null 2>&1 &
  sleep 4
fi
ip link set usb0 up 2>/dev/null || true
ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

# 7. Start powerd and cryptohomed (needed for session_manager power/crypto clients)
/usr/sbin/powerd >/tmp/powerd.log 2>&1 &
/usr/sbin/cryptohomed --noclose >/tmp/cryptohomed.log 2>&1 &
sleep 3

# 8. Run ui-pre-start env preparations (cgroup dirs etc) by running initctl start ui (which executes tmpfiles + pre-start + exec)
# Ensure chrome_dev.conf is present
pkill -9 frecon 2>/dev/null || true
initctl stop boot-splash 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true

# Start ui via native Upstart job (with clean ui.conf that has no empty arg and no hanging post-stop)
initctl start ui >/dev/null 2>&1 || true

# 9. Background supervisor: keep brightness max, keep usb0 IP, and if ui dies within first 2 minutes restart via same working sequence
setsid sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  sleep 15
  initctl stop powerd >/dev/null 2>&1 || true
  for i in $(seq 1 200); do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    sleep 2
  done
' >/dev/null 2>&1 </dev/null &

# Keep this script alive a bit then exit cleanly
sleep 5
exit 0
'''
Path('/tmp/elish-ramos-master.sh').write_text(orchestrator)

# Trigger orchestrator reliably via a startup event that is ALREADY firing on the tablet!
# From v36 diagnostic: boot-services IS start/running, elish-ts-bridge (start on starting boot-services) DID start and IS running!
# So `start on starting boot-services` GUARANTEED to fire!
# Use a non-blocking background launch in pre-start so task returns 0 immediately:
master_job = '''description "Master RAM bringup orchestrator"
author "elish"
start on starting boot-services
task
script
  exec setsid /sbin/elish-ramos-master.sh >/tmp/master.log 2>&1 </dev/null &
end script
'''
Path('/tmp/master-job.conf').write_text(master_job)

# Touch bridge job
ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on starting boot-services
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts_job37.conf').write_text(ts_job)

# Clean ui.conf (remove empty CHROME_COMMAND_FLAG argument; keep all env and tmpfiles and pre-start; remove post-stop script that can hang)
s.run(['debugfs', '-R', 'dump /etc/init/ui.conf /tmp/ui37_orig.conf', str(root)], check=True, capture_output=True)
u_lines = Path('/tmp/ui37_orig.conf').read_text().splitlines()
u_out = []
skip_ps = False
for l in u_lines:
    if l.startswith('post-start') or l.startswith('post-stop'):
        if l.strip().endswith('script'):
            skip_ps = True
        continue
    if skip_ps:
        if l.strip() == 'end script':
            skip_ps = False
        continue
    if '"${CHROME_COMMAND_FLAG}"' in l:
        continue
    u_out.append(l)
# Remove post-start exec too
u_final = '\n'.join(l for l in u_out if not l.startswith('post-start') and not l.startswith('post-stop')) + '\n'
Path('/tmp/ui37.conf').write_text(u_final)
print('ui37.conf exec tail:')
print(u_final[-450:])

conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev37.conf').write_text(conf)

hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow37_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow37_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow37_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak37').write_text(pub + '\n')
Path('/tmp/sshd37.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev37.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts_job37.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/sbin/elish-ramos-master.sh', Path('/tmp/elish-ramos-master.sh'), 0o100755),
    ('/etc/init/elish-ramos-master.conf', Path('/tmp/master-job.conf'), 0o100644),
    ('/etc/init/ui.conf', Path('/tmp/ui37.conf'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow37_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak37'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak37'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd37.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers37'), 0o100440),
]
Path('/tmp/sudoers37').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

# Remove old startup override / worker conf from previous attempts (base doesn't have them, clean base used)
cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d', 'mkdir /var/lib/dbus']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

clobber_noop = Path('/tmp/noop_clobber37.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += ['rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

# Replace wpasupplicant.conf and shill.conf with manual-only start so native jobs don't race our orchestrator!
Path('/tmp/wpa_manual.conf').write_text('description "wpa manual"\nstart on manual-wpa\n')
Path('/tmp/shill_manual.conf').write_text('description "shill manual"\nstart on manual-shill\n')
cmds += ['rm /etc/init/wpasupplicant.conf', 'write /tmp/wpa_manual.conf /etc/init/wpasupplicant.conf', 'set_inode_field /etc/init/wpasupplicant.conf mode 0100644']
cmds += ['rm /etc/init/shill.conf', 'write /tmp/shill_manual.conf /etc/init/shill.conf', 'set_inode_field /etc/init/shill.conf mode 0100644']

# Also make dbus.conf not kill system when stopped (and not auto-start on boot-services before machine-id)
Path('/tmp/dbus_manual.conf').write_text('description "dbus manual"\nstart on manual-dbus\n')
cmds += ['rm /etc/init/dbus.conf', 'write /tmp/dbus_manual.conf /etc/init/dbus.conf', 'set_inode_field /etc/init/dbus.conf mode 0100644']

sf = Path('/tmp/dbg-v37.cmds')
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
print('gz v37 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v37 UNIFIED READY')
