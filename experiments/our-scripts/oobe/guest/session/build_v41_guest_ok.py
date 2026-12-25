from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v41')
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
icd_file = Path('/tmp/icd_v41.json')
icd_file.write_text(json.dumps(icd) + '\n')

# Touch bridge source (from v40, dynamic device lookup + udev rules by name)
ts_src = r'''#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <dirent.h>

static void emit(int ufd, unsigned short type, unsigned short code, int value) {
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type; ev.code = code; ev.value = value;
    if (write(ufd, &ev, sizeof(ev)) < 0) {}
}

int main(void) {
    umask(0);
    mkdir("/etc/udev/rules.d", 0755);
    FILE *rf = fopen("/etc/udev/rules.d/90-elis-ts-bridge.rules", "w");
    if (rf) {
        fprintf(rf, "SUBSYSTEM==\"input\", ATTRS{name}==\"ElisTouchScreen\", ENV{ID_INPUT_TOUCHSCREEN}=\"1\", ENV{ID_INPUT_TABLET}=\"1\"\n");
        fclose(rf);
        system("udevadm control --reload-rules >/dev/null 2>&1");
    }
    int src = -1;
    for (int i = 0; i < 60; i++) {
        DIR *d = opendir("/sys/class/input");
        if (d) {
            struct dirent *de;
            while ((de = readdir(d))) {
                if (strncmp(de->d_name, "event", 5) != 0) continue;
                char p[256], nm[128] = {0};
                snprintf(p, sizeof(p), "/sys/class/input/%s/device/name", de->d_name);
                FILE *f = fopen(p, "r");
                if (f) {
                    if (fgets(nm, sizeof(nm), f)) {
                        nm[strcspn(nm, "\r\n")] = 0;
                        if (!strcmp(nm, "NVTCapacitiveTouchScreen")) {
                            char devp[64]; snprintf(devp, sizeof(devp), "/dev/input/%s", de->d_name);
                            src = open(devp, O_RDONLY);
                        }
                    }
                    fclose(f);
                }
            }
            closedir(d);
        }
        if (src >= 0) break;
        usleep(500000);
    }
    if (src < 0) return 1;
    ioctl(src, EVIOCGRAB, 1);
    int ufd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
    if (ufd < 0) return 1;
    ioctl(ufd, UI_SET_EVBIT, EV_SYN); ioctl(ufd, UI_SET_EVBIT, EV_ABS); ioctl(ufd, UI_SET_EVBIT, EV_KEY);
    ioctl(ufd, UI_SET_KEYBIT, BTN_TOUCH);
    ioctl(ufd, UI_SET_ABSBIT, ABS_X); ioctl(ufd, UI_SET_ABSBIT, ABS_Y);
    ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_X); ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_Y); ioctl(ufd, UI_SET_ABSBIT, ABS_MT_TRACKING_ID);
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_TRACKING_ID, .absinfo = { .minimum = 0, .maximum = 65535 } });
    struct uinput_setup us; memset(&us, 0, sizeof(us));
    snprintf(us.name, UINPUT_MAX_NAME_SIZE, "ElisTouchScreen");
    us.id.bustype = BUS_USB; us.id.vendor = 0x04f3; us.id.product = 0x2516; us.id.version = 1;
    ioctl(ufd, UI_DEV_SETUP, &us); ioctl(ufd, UI_DEV_CREATE);
    sleep(1);
    system("for e in /sys/class/input/event*; do if grep -q '^ElisTouchScreen' $e/device/name 2>/dev/null; then udevadm trigger --action=change $e >/dev/null 2>&1; fi; done");
    int down = 0, tid = 10, cur_x = 0, cur_y = 0;
    struct input_event ev[64];
    for (;;) {
        ssize_t n = read(src, ev, sizeof(ev));
        if (n <= 0) { usleep(5000); continue; }
        int cnt = n / sizeof(struct input_event);
        int has_syn = 0;
        for (int i = 0; i < cnt; i++) {
            struct input_event *e = &ev[i];
            if (e->type == EV_ABS && e->code == ABS_MT_TRACKING_ID) {
                if (e->value < 0) { if (down) { emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, -1); emit(ufd, EV_KEY, BTN_TOUCH, 0); down = 0; } }
                else { if (!down) { emit(ufd, EV_KEY, BTN_TOUCH, 1); tid++; emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, tid); down = 1; } }
            } else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_X) { cur_x = e->value; if (down) { emit(ufd, EV_ABS, ABS_X, cur_x); emit(ufd, EV_ABS, ABS_MT_POSITION_X, cur_x); } }
            else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_Y) { cur_y = e->value; if (down) { emit(ufd, EV_ABS, ABS_Y, cur_y); emit(ufd, EV_ABS, ABS_MT_POSITION_Y, cur_y); } }
            else if (e->type == EV_SYN && e->code == SYN_REPORT) has_syn = 1;
        }
        if (has_syn) emit(ufd, EV_SYN, SYN_REPORT, 0);
    }
    return 0;
}
'''
Path('/mnt/e/AI2/tmp/ts_v41_saved.c').write_text(ts_src)
Path('/tmp/ts_v41.c').write_text(ts_src)
Path('/tmp/ts_v41.c').write_text(ts_src)
ts_bin = Path('/tmp/ts_v41_bin')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ts_v41.c', '-o', str(ts_bin)], check=True)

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
Path('/tmp/reboot41.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot41_bin')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot41.c', '-o', str(reboot_bin)], check=True)

# Clean ui.conf that PROVED working to bring up session_manager+chrome in v40:
# - NO tmpfiles stanza
# - NO post-start / post-stop blocks
# - NO empty CHROME_COMMAND_FLAG
# - plain minijail0 exec /sbin/session_manager (NO --login-manager flag needed! v40 test without flag reached chrome process)
# - keep LSB_RELEASE env vars as safety

ui_conf = '''description "User Interface"
start on manual-start-ui-clean
stop on starting pre-shutdown
respawn
respawn limit 5 15
oom score never

env UI_LOG_DIR=/var/log/ui
env UI_LOG_FILE=ui.LATEST
env UI_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui
env CHROME_FREEZER_CGROUP_DIR=/sys/fs/cgroup/freezer/ui/chrome_renderers
env UI_CPU_CGROUP_DIR=/sys/fs/cgroup/cpu/ui
env LSB_RELEASE="16700.56.23.11 (Release Build v23.1) stable-channel arm64-vmware-com"

exec minijail0 -i --no-default-runtime-environment \
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
'''
Path('/tmp/ui41.conf').write_text(ui_conf)

# Master daemon: strictly ordered, NO pgrep self-matching bugs!
master_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >>/var/log/master41.log 2>&1
echo "=== MASTER 41 START ==="

mkdir -p /var/lib/dbus /run/dbus /run/mojo /run/wpa_supplicant /var/lib/shill /var/lib/wpa_supplicant /run/session_manager /run/chrome /run/namespaces /run/daemon-store /run/daemon-store-cache /var/lib/chronos /home/.shadow /home/user /home/root /run/cryptohome/ephemeral_mount /var/log/ui
chown wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || true
chown shill:shill /var/lib/shill 2>/dev/null || true
chmod 0755 /run/session_manager /run/namespaces /var/lib/chronos
chmod 0711 /home/.shadow
chmod 1777 /tmp /run/chrome

# IMPORTANT: mnt_chrome MUST BE A REGULAR WRITABLE FILE for session_manager to start (tmpfiles requires it)!
rm -rf /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Start dbus via native Upstart service
initctl start dbus 2>&1 || true
sleep 3

# Start mojo_service_manager directly (check with ps comm truncated name 'mojo_service_ma' via exact args without self-match using brackets trick)
if ! ps -eo args | grep "[m]ojo_service_manager" >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
fi
sleep 2
ls -la /run/mojo/

# WiFi: set MAC before wpasupplicant/shill. Loop until wlan0 exists and MAC set.
for k in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
  mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
  if [ -n "$mac" ]; then
    if [ "$mac" = "00:00:00:00:00:00" ]; then
      ip link set wlan0 down 2>/dev/null || true
      ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
      ip link set wlan0 up 2>/dev/null || true
    else
      break
    fi
  fi
  sleep 1
done
echo "wlan0 MAC: $(cat /sys/class/net/wlan0/address 2>/dev/null)"

initctl start wpasupplicant 2>&1 || true
sleep 2
# Re-assert MAC before starting shill
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

initctl start network-services 2>&1 || true
initctl start shill 2>&1 || true
sleep 2

# Protect usb0 IP in background (never touch shill again!)
(
  while true; do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    sleep 1
  done
) >/dev/null 2>&1 &

# Run chromeos_startup to create /run/chromeos-config (session_manager needs it). Kernel blocks any reboot!
TERM=xterm timeout 20 chromeos_startup --verbosity=1 --encrypted_stateful >/run/chromeos_startup.log 2>&1 || true

# Ensure dbus and mojo still running after chromeos_startup
if ! pgrep -x dbus-daemon >/dev/null 2>&1; then
  initctl start dbus 2>&1 || true
  sleep 3
fi
if ! ps -eo args | grep "[m]ojo_service_manager" >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
  sleep 1
fi

# Start powerd & cryptohomed via native Upstart (DO NOT KILL powerd - session_manager needs it!)
initctl start powerd 2>&1 || true
initctl start cryptohomed 2>&1 || true
sleep 4
# CRITICAL: if tmpfiles inside cryptohomed startup or chromeos_startup touched mnt_chrome, verify it is still a plain regular file!
if mount | grep -q "mnt_chrome"; then
  umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
fi
rm -rf /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

restorecon -RF /run/cryptohome /run/daemon-store /var/lib/chronos /home/user /home/root 2>/dev/null || true

# Start touch bridge via Upstart
initctl start elish-ts-bridge 2>&1 || true
sleep 2

# Start native ui via Upstart
pkill -9 frecon 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 10

# Never kill powerd (brightness is kept at max in loop below!)
while true; do
  echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
  # Keep mnt_chrome clean regular file if nothing is using it
  if mount | grep -q "mnt_chrome" && ! pgrep -x session_manager >/dev/null 2>&1; then
    umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
    touch /run/namespaces/mnt_chrome
    chmod 666 /run/namespaces/mnt_chrome
  fi
  sleep 2
done
'''
Path('/tmp/elish-master41.sh').write_text(master_sh)

master_job = '''description "Master RAM bringup 41"
start on starting boot-services
respawn
respawn limit 3 30
exec /sbin/elish-master41.sh
'''
Path('/tmp/master41.conf').write_text(master_job)

ts_job = '''description "Touchscreen bridge"
start on manual-start-ts
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts41.conf').write_text(ts_job)

# Keep dbus, wpasupplicant, shill, cryptohomed, powerd starting manual-only or boot-services? Master starts them via initctl, so manual-only avoids races:
def dump_base(rel, out):
    Path(out).unlink(missing_ok=True)
    s.run(['debugfs', '-R', f'dump {rel} {out}', str(base)], check=True, capture_output=True)
    return Path(out).read_text(errors='replace')

orig_dbus = dump_base('/etc/init/dbus.conf', '/tmp/orig_dbus41.conf').replace('  reboot\n', '  true\n').replace('start on starting boot-services', 'start on manual-dbus')
orig_wpa = dump_base('/etc/init/wpasupplicant.conf', '/tmp/orig_wpa41.conf').replace('start on started boot-services', 'start on manual-wpa').replace('stop on stopping boot-services', '')
orig_shill = dump_base('/etc/init/shill.conf', '/tmp/orig_shill41.conf').replace('start on started network-services  and started wpasupplicant', 'start on manual-shill').replace('stop on starting pre-shutdown', '')
orig_crypto = dump_base('/etc/init/cryptohomed.conf', '/tmp/orig_crypto41.conf')
# cryptohomed clean: start manual, no post-start gdbus wait
c_out = []
skip_block = False
for l in orig_crypto.splitlines():
    if l.startswith('start on'):
        c_out.append('start on manual-cryptohome')
        continue
    if l.startswith('      and started'):
        continue
    if l.startswith('post-start script'):
        skip_block = True
        continue
    if skip_block:
        if l.strip() == 'end script':
            skip_block = False
        continue
    if l.startswith('stop on'):
        continue
    c_out.append(l)
orig_crypto_clean = '\n'.join(c_out) + '\n'

Path('/tmp/dbus41.conf').write_text(orig_dbus)
Path('/tmp/wpa41.conf').write_text(orig_wpa)
Path('/tmp/shill41.conf').write_text(orig_shill)
Path('/tmp/crypto41.conf').write_text(orig_crypto_clean)

conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev41.conf').write_text(conf)

hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow41_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow41_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow41_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak41').write_text(pub + '\n')
Path('/tmp/sshd41.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev41.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/sbin/elish-master41.sh', Path('/tmp/elish-master41.sh'), 0o100755),
    ('/etc/init/elish-master41.conf', Path('/tmp/master41.conf'), 0o100644),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts41.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/etc/init/ui.conf', Path('/tmp/ui41.conf'), 0o100644),
    ('/etc/init/dbus.conf', Path('/tmp/dbus41.conf'), 0o100644),
    ('/etc/init/wpasupplicant.conf', Path('/tmp/wpa41.conf'), 0o100644),
    ('/etc/init/shill.conf', Path('/tmp/shill41.conf'), 0o100644),
    ('/etc/init/cryptohomed.conf', Path('/tmp/crypto41.conf'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow41_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak41'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak41'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd41.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers41'), 0o100440),
]
Path('/tmp/sudoers41').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d', 'mkdir /var/lib/dbus']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

for old in ['/etc/init/elish-pre-desktop.conf', '/etc/init/elish-ramos-master.conf', '/etc/init/ui.override']:
    cmds.insert(0, f'rm {old}')

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

clobber_noop = Path('/tmp/noop_clobber41.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += ['rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

# Keep powerd auto-start on boot-services? No, master starts it via initctl start powerd. Keep original powerd.conf (it starts on started boot-services) -> OK powerd running from boot is good for session_manager! Brightness kept at 2047 by master loop.

sf = Path('/tmp/dbg-v41.cmds')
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
                    b = inp.read(16 * 1024 * 1024)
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
                b = f.read(16 * 1024 * 1024)
                if not b:
                    break
                g.write(b)
hd = hashlib.sha256(disk.read_bytes()).hexdigest()
hm = hashlib.sha256()
tot = 0
with gzip.open(tmp_gz, 'rb') as g:
    while True:
        b = g.read(16 * 1024 * 1024)
        if not b:
            break
        hm.update(b)
        tot += len(b)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('v41 gz READY - clean state for first-time guest login')
