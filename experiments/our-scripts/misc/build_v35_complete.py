from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v35')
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
icd_file = Path('/tmp/icd_v35.json')
icd_file.write_text(json.dumps(icd) + '\n')

# Touch bridge binary
ts_bin = Path('/tmp/ts_bridge_auto_static')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(ts_bin)], check=True)

# Safe reboot (only bootloader when arg contains bootloader/fastboot)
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
Path('/tmp/reboot_safe35.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot_safe35')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot_safe35.c', '-o', str(reboot_bin)], check=True)

# Master RAM boot bring-up script run from Upstart startup job (after basic pre-startup)
bringup_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mkdir -p /var/lib/dbus /run/dbus /run/mojo /run/cryptohome /run/namespaces/mnt_chrome /var/lib/chronos /run/daemon-store /run/daemon-store-cache /var/log/ui /var/log/chrome /home/.shadow
if [ -e /run/namespaces/mnt_chrome ] && [ ! -d /run/namespaces/mnt_chrome ]; then
  rm -f /run/namespaces/mnt_chrome
  mkdir -p /run/namespaces/mnt_chrome
fi
chmod 0755 /run/namespaces /run/namespaces/mnt_chrome /run/daemon-store /run/daemon-store-cache /var/lib/chronos
chmod 1777 /tmp 2>/dev/null || true
mount --make-rshared / 2>/dev/null || true
mount --make-rshared /run 2>/dev/null || true
rm -f /var/lib/dbus/machine-id /run/dbus.pid
dbus-uuidgen --ensure 2>/dev/null || true
restorecon -RF /run/namespaces /run/cryptohome /var/lib/chronos >/dev/null 2>&1 || true

# Start D-Bus system bus
if [ ! -S /run/dbus/system_bus_socket ]; then
  dbus-daemon --system --fork >/dev/null 2>&1 || true
  sleep 2
fi

# Start mojo service manager directly so Chrome can connect
if ! pgrep -x mojo_service_manager >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
  sleep 2
fi

# Set WiFi MAC and bring link up before wpasupplicant/shill
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Bring up USB RNDIS usb0 network IP so PC SSH never drops
ip link set usb0 up 2>/dev/null || true
ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

# Start wpasupplicant (WiFi supplicant) via its init job
initctl start wpasupplicant >/dev/null 2>&1 || true
# Start shill via upstart AFTER ip is set, and start background IP guard loop for usb0
initctl start shill >/dev/null 2>&1 || true

# Start powerd + cryptohomed before ui so session_manager reads valid power/crypto state
initctl start powerd >/dev/null 2>&1 || true
initctl start cryptohomed >/dev/null 2>&1 || true
sleep 2

# Start background guard loop: keeps usb0 IP + max brightness + kills frecon
cat > /usr/sbin/elish-keepalive.sh <<'EOF'
#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
for i in $(seq 1 180); do
  ip link set usb0 up 2>/dev/null || true
  ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
  echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
  if [ "$i" -gt 8 ] && [ "$i" -lt 20 ]; then
    initctl stop powerd 2>/dev/null || true
  fi
  sleep 2
done
EOF
chmod 755 /usr/sbin/elish-keepalive.sh
setsid /usr/sbin/elish-keepalive.sh >/dev/null 2>&1 </dev/null &

# Kill frecon and boot splash before launching ui
initctl stop boot-splash 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true

# Start ui cleanly using native minijail0 exec (no empty CHROME_COMMAND_FLAG)
exec minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >> /var/log/ui/ui-manual.log 2>&1
'''
Path('/tmp/ramos-bringup.sh').write_text(bringup_sh)

# startup.conf runs our bringup directly (as a script background task so upstart doesn't block; we let session_manager run inside startup job)
startup_conf = '''description "RAM startup with D-Bus, WiFi, Touch, UI"
author "elish"
oom score never
start on stopped pre-startup
console output
script
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  exec /sbin/ramos-bringup.sh
end script
'''
Path('/tmp/startup35.conf').write_text(startup_conf)

# ui.override to prevent native ui from double-starting or conflicting; make ui manual only (bringup launches session_manager directly)
ui_override = 'start on manual-start-native-ui\n'
Path('/tmp/ui35.override').write_text(ui_override)

# Touch bridge job: starts on boot-services, touch bridge itself loops 15s waiting for event2, but we want it AFTER chrome starts so udev rule is in place -> start 5s before session_manager? Bridge creates uinput + rule, then sleep before chrome?
# Better: start bridge at startup (parallel with session_manager); bridge script creates uinput and udev rule BEFORE chrome finishes modeset (~4s), so Chrome sees it cleanly!
ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on starting boot-services
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts_job35.conf').write_text(ts_job)

# Enable wpasupplicant (it listens on D-Bus system bus for shill; starts on manual/started dbus) -> override so it starts with system
wpa_override = '''start on started dbus
'''
Path('/tmp/wpa35.override').write_text(wpa_override)

# chrome_dev.conf working graphics + touch + test api
conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev35.conf').write_text(conf)

# Root SSH password (elish) + pubkey
hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow35_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow35_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow35_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak35').write_text(pub + '\n')
Path('/tmp/sshd35.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev35.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts_job35.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/sbin/ramos-bringup.sh', Path('/tmp/ramos-bringup.sh'), 0o100755),
    ('/etc/init/startup.conf', Path('/tmp/startup35.conf'), 0o100644),
    ('/etc/init/ui.override', Path('/tmp/ui35.override'), 0o100644),
    ('/etc/init/wpasupplicant.override', Path('/tmp/wpa35.override'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow35_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak35'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak35'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd35.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers35'), 0o100440),
]
Path('/tmp/sudoers35').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']

# Root .ssh dir mode
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

# Disable clobber-state (noop)
clobber_noop = Path('/tmp/noop_clobber35.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += [f'rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

sf = Path('/tmp/dbg-v35.cmds')
sf.write_text('\n'.join(cmds) + '\n')
r = s.run(['debugfs', '-w', '-f', str(sf), str(root)], capture_output=True, text=True, timeout=900)
errs = [l for l in r.stdout.splitlines() if l.startswith('do_write_internal') or 'Could not allocate' in l]
assert not errs, errs[:5]
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Also pre-create dbus machine-id directory /var/lib/dbus and run/dbus in ext4 so dbus-uuidgen never fails on first run
Path('/tmp/prepare_ext4_dirs.py')
s.run(['debugfs', '-w', '-R', 'mkdir /var/lib/dbus', str(root)], capture_output=True)
s.run(['e2fsck', '-fy', str(root)], check=True, timeout=600)

# Also disable ui-pre-start set -e issues (not called by our bringup, good)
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
print('gz v35 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v35 COMPLETE READY')
