from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v38')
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
icd_file = Path('/tmp/icd_v38.json')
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
Path('/tmp/reboot_safe38.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot_safe38')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot_safe38.c', '-o', str(reboot_bin)], check=True)

# Extract pristine original startup.conf, dbus.conf, wpasupplicant.conf, shill.conf from instrumented base to restore original Upstart services!
def dump_base(rel, out):
    Path(out).unlink(missing_ok=True)
    s.run(['debugfs', '-R', f'dump {rel} {out}', str(base)], check=True, capture_output=True)
    return Path(out).read_text(errors='replace')

orig_startup = dump_base('/etc/init/startup.conf', '/tmp/orig_startup38.conf')
orig_dbus = dump_base('/etc/init/dbus.conf', '/tmp/orig_dbus38.conf')
orig_wpa = dump_base('/etc/init/wpasupplicant.conf', '/tmp/orig_wpa38.conf')
orig_shill = dump_base('/etc/init/shill.conf', '/tmp/orig_shill38.conf')
print('orig startup.conf exec:', [l for l in orig_startup.splitlines() if 'exec' in l])

# Make original startup.conf run our RAM preparation and emit boot-services instead of failing chromeos_startup on /var mount!
# startup.conf start on stopped pre-startup -> task -> exec script:
# Our custom startup.conf keeps `start on stopped pre-startup` (standard Upstart boot chain fires `startup` -> `pre-startup`? Let's also emit startup from a fallback job that runs on starting boot-services).
# Actually what event starts boot-services natively on ChromeOS? system-services or startup?
# Check which jobs emit or start on `startup` or `boot-services` in original rootfs:
s.run(['bash', '-c', 'mkdir -p /tmp/ini-ex38; for i in $(debugfs -R "ls -p /etc/init" ' + str(base) + ' 2>/dev/null | awk -F/ "{print \\$6}" | grep conf$); do debugfs -R "dump /etc/init/$i /tmp/ini-ex38/$i" ' + str(base) + ' >/dev/null 2>&1; done'], check=False)
for f in sorted(Path('/tmp/ini-ex38').glob('*.conf')):
    t = f.read_text(errors='replace')
    for l in t.splitlines():
        if 'emit boot-services' in l or l.startswith('start on startup') or l.startswith('start on started startup'):
            print(f'{f.name}: {l}')

# Custom startup.conf: keep start on stopped pre-startup (native chain), also emit 'startup' from an init trigger so pre-startup always runs
startup_conf = '''description "RAM startup"
author "elish"
oom score never
start on stopped pre-startup
task
script
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  mkdir -p /var/lib/dbus /run/dbus /run/wpa_supplicant /var/lib/shill /var/lib/wpa_supplicant /run/session_manager
  chown wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || true
  chown shill:shill /var/lib/shill 2>/dev/null || true
  chmod 0755 /run/session_manager
  # Ensure wlan0 MAC is valid BEFORE wpasupplicant and shill start
  /bin/ip link set wlan0 down 2>/dev/null || true
  /bin/ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
  /bin/ip link set wlan0 up 2>/dev/null || true
  # Run chromeos_startup to create /run/chromeos-config & needed files, tolerate non-zero exit
  TERM=xterm timeout 25 chromeos_startup --verbosity=1 --encrypted_stateful >/run/chromeos_startup.log 2>&1 || true
  # Re-assert wlan0 MAC after chromeos_startup
  /bin/ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
  /bin/ip link set wlan0 up 2>/dev/null || true
  # Emit boot-services so native dbus, wpasupplicant, shill (via network-services) start cleanly via Upstart!
  initctl emit boot-services
end script
'''
Path('/tmp/startup38.conf').write_text(startup_conf)

# Also a fallback task that emits 'startup' after 5s if pre-startup hasn't fired yet (in case init started without default 'startup' event)
fallback_startup_job = '''description "Ensure initial startup event emitted"
start on started boot-services
task
exec /bin/true
'''
# Better: add a job `start on stopped startup` that ensures nothing missing; and trigger `initctl emit startup` via boot-services if ui not running?
# Since boot-services is running in every boot on this RAM root (elish-ts-bridge started!), `starting boot-services` DID fire in v36/37!
# Why didn't elish-ramos-master run in v37? Because I wrapped `exec setsid ... &` inside a `task` stanza - Upstart task waits for forked child or exits immediately; setsid child got killed or $0 confusion.
# Simple fix: run orchestration directly as a `task` WITHOUT `&` for the setup part, and let it exit after `initctl start ui`!
setup_task = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >/tmp/ramos-setup.log 2>&1
echo "RAMOS SETUP START"
mkdir -p /var/lib/dbus /run/dbus /run/wpa_supplicant /var/lib/shill /var/lib/wpa_supplicant /run/session_manager
chown wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || true
chown shill:shill /var/lib/shill 2>/dev/null || true
chmod 0755 /run/session_manager
chmod 1777 /tmp

# Set MAC first
/bin/ip link set wlan0 down 2>/dev/null || true
/bin/ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
/bin/ip link set wlan0 up 2>/dev/null || true

# Start native dbus via Upstart!
initctl start dbus || true
sleep 3
initctl status dbus

# Start native wpasupplicant via Upstart (with proper wpa user, dbus policy, pre-start chown)
initctl start wpasupplicant || true
sleep 2
initctl status wpasupplicant

# Start native shill via Upstart (network-services also starts iptables)
initctl start network-services || true
initctl start shill || true
sleep 5
initctl status shill

# Restore usb0 debug IP and enable persistent keepalive
/bin/ip link set usb0 up 2>/dev/null || true
/bin/ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true

# Enable WiFi in shill via D-Bus (Manager path is '/')
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.EnableTechnology string:wifi || true

# Start powerd and cryptohomed via Upstart (needed for session_manager)
initctl start powerd || true
initctl start cryptohomed || true
sleep 3

# Run chromeos_startup to generate /run/chromeos-config etc needed by session_manager (chrome_setup)
# Must run before ui so session_manager doesn't fail chrome_setup.has_value()
if [ ! -f /run/chromeos-config/private/etc/cros-config.json ] && [ ! -d /run/chromeos-config/v1 ]; then
  TERM=xterm timeout 25 chromeos_startup --verbosity=1 --encrypted_stateful >/run/chromeos_startup.log 2>&1 || true
fi
# Ensure dbus is still running after chromeos_startup (chromeos_startup may not kill dbus)
if ! pgrep -x dbus-daemon >/dev/null 2>&1; then
  rm -f /run/dbus.pid
  initctl start dbus || true
  sleep 2
fi

# Ensure mojo_service_manager is running
if ! pgrep -x mojo_service_manager >/dev/null 2>&1; then
  initctl start mojo_service_manager >/dev/null 2>&1 || true
  sleep 2
  pgrep -x mojo_service_manager >/dev/null 2>&1 || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
fi

# Kill frecon and start native ui via Upstart (with our cleaned ui.conf without empty CHROME_COMMAND_FLAG)
pkill -9 frecon 2>/dev/null || true
initctl start ui || true
sleep 10
pkill -9 frecon 2>/dev/null || true
initctl status ui

echo "RAMOS SETUP DONE"
exit 0
'''
Path('/tmp/ramos-setup.sh').write_text(setup_task)

# Trigger ramos-setup from starting boot-services (non-blocking, detached properly with setsid + full redirection so no tty/pipe inherited)
master_job = '''description "RAM setup task"
start on starting boot-services
task
script
  /sbin/elish-ramos-setup.sh >/tmp/setup-run.log 2>&1
end script
'''
Path('/tmp/master38-job.conf').write_text(master_job)

# Start it directly on 'starting boot-services' using `exec` with & inside script is fine if script exits; Upstart task only tracks main script PID, children detached by setsid survive!
master_job2 = '''description "RAM setup task"
start on starting boot-services
task
script
  setsid /sbin/elish-ramos-setup.sh >/tmp/setup-run.log 2>&1 </dev/null &
  exit 0
end script
'''
Path('/tmp/master38-job.conf').write_text(master_job2)

# Keepalive loop as a proper Upstart service (start on started boot-services, respawn, NO task!) so it runs forever protecting usb0 IP & brightness & touch bridge
keepalive_job = '''description "usb0 debug IP and brightness keepalive"
start on started boot-services
respawn
script
  while true; do
    /bin/ip link set usb0 up 2>/dev/null || true
    /bin/ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    sleep 1
  done
end script
'''
Path('/tmp/keepalive-job.conf').write_text(keepalive_job)

ts_job = '''description "Touchscreen compatibility bridge"
author "elish"
start on starting boot-services
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts_job38.conf').write_text(ts_job)

# Clean ui.conf (no empty CHROME_COMMAND_FLAG, no blocking post-start/post-stop, start on manual so our orchestrator starts it cleanly after dbus/powerd ready)
s.run(['debugfs', '-R', 'dump /etc/init/ui.conf /tmp/ui38_orig.conf', str(root)], check=True, capture_output=True)
u_lines = Path('/tmp/ui38_orig.conf').read_text().splitlines()
u_out = []
skip_ps = False
for l in u_lines:
    if l.startswith('start on'):
        u_out.append('start on manual-start-clean-ui')
        continue
    if l.startswith('stop on'):
        continue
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
u_final = '\n'.join(u_out) + '\n'
Path('/tmp/ui38.conf').write_text(u_final)

# Add udev rule to set wlan0 MAC as soon as interface is added (before shill/wpasupplicant even run)
Path('/tmp/99-wlan-mac.rules').write_text('SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/ip link set dev wlan0 address 02:11:22:33:44:55"\n')

conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev38.conf').write_text(conf)

hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow38_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow38_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow38_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak38').write_text(pub + '\n')
Path('/tmp/sshd38.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev38.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts_job38.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/sbin/elish-ramos-setup.sh', Path('/tmp/ramos-setup.sh'), 0o100755),
    ('/etc/init/elish-ramos-setup.conf', Path('/tmp/master38-job.conf'), 0o100644),
    ('/etc/init/elish-ramos-keepalive.conf', Path('/tmp/keepalive-job.conf'), 0o100644),
    ('/etc/udev/rules.d/99-elish-wlan-mac.rules', Path('/tmp/99-wlan-mac.rules'), 0o100644),
    ('/etc/init/ui.conf', Path('/tmp/ui38.conf'), 0o100644),
    # Restore original native dbus, wpasupplicant, shill Upstart configs so D-Bus policies & permissions are 100% native!
    ('/etc/init/dbus.conf', Path('/tmp/orig_dbus38.conf'), 0o100644),
    ('/etc/init/wpasupplicant.conf', Path('/tmp/orig_wpa38.conf'), 0o100644),
    ('/etc/init/shill.conf', Path('/tmp/orig_shill38.conf'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow38_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak38'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak38'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd38.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers38'), 0o100440),
]
Path('/tmp/sudoers38').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d', 'mkdir /var/lib/dbus', 'mkdir /etc/udev/rules.d']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

clobber_noop = Path('/tmp/noop_clobber38.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += ['rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

# Remove dbus.conf post-stop 'reboot' so stopping dbus never reboots!
Path('/tmp/orig_dbus38_noreboot.conf').write_text(orig_dbus.replace('  reboot\n', '  /sbin/reboot\n'))
cmds += ['rm /etc/init/dbus.conf', 'write /tmp/orig_dbus38_noreboot.conf /etc/init/dbus.conf', 'set_inode_field /etc/init/dbus.conf mode 0100644']

# Remove startup.conf override conflict from base? Base had startup.override console output which is harmless.

sf = Path('/tmp/dbg-v38.cmds')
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
print('gz v38 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v38 NATIVE READY')
