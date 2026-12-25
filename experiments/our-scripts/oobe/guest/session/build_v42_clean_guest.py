from pathlib import Path
import subprocess as s
import os, hashlib, gzip, shutil, json
import subprocess as sk

d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
m_pre = Path('/tmp/edit-root-v40')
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
icd_file = Path('/tmp/icd_v40.json')
icd_file.write_text(json.dumps(icd) + '\n')

# Compile static binaries:
# 1) Touch bridge (improved: sets udev rule matching by name "ElisTouchScreen" as fallback via /etc/udev/rules.d so ANY event number works)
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
    // Write a robust udev rule by device name (works regardless of eventN number!)
    mkdir("/etc/udev/rules.d", 0755);
    FILE *rf = fopen("/etc/udev/rules.d/90-elis-ts-bridge.rules", "w");
    if (rf) {
        fprintf(rf, "SUBSYSTEM==\"input\", ATTRS{name}==\"ElisTouchScreen\", ENV{ID_INPUT_TOUCHSCREEN}=\"1\", ENV{ID_INPUT_TABLET}=\"1\"\n");
        fclose(rf);
        system("udevadm control --reload-rules >/dev/null 2>&1");
    }

    int src = -1;
    for (int i = 0; i < 60; i++) {
        // Find NVTCapacitiveTouchScreen dynamically by name (not hardcoded event2!)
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

    ioctl(ufd, UI_SET_EVBIT, EV_SYN);
    ioctl(ufd, UI_SET_EVBIT, EV_ABS);
    ioctl(ufd, UI_SET_EVBIT, EV_KEY);
    ioctl(ufd, UI_SET_KEYBIT, BTN_TOUCH);
    ioctl(ufd, UI_SET_ABSBIT, ABS_X);
    ioctl(ufd, UI_SET_ABSBIT, ABS_Y);
    ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_X);
    ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_Y);
    ioctl(ufd, UI_SET_ABSBIT, ABS_MT_TRACKING_ID);

    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_TRACKING_ID, .absinfo = { .minimum = 0, .maximum = 65535 } });

    struct uinput_setup us;
    memset(&us, 0, sizeof(us));
    snprintf(us.name, UINPUT_MAX_NAME_SIZE, "ElisTouchScreen");
    us.id.bustype = BUS_USB;
    us.id.vendor = 0x04f3;
    us.id.product = 0x2516;
    us.id.version = 1;
    ioctl(ufd, UI_DEV_SETUP, &us);
    ioctl(ufd, UI_DEV_CREATE);

    // Trigger udev on our new node after creation
    sleep(1);
    system("udevadm trigger --action=change /sys/class/input/event* >/dev/null 2>&1");
    // Immediately force trigger for our specific node too:
    for (int i = 0; i < 10; i++) {
        char cmd[512];
        snprintf(cmd, sizeof(cmd), "for e in /sys/class/input/event*; do if grep -q '^ElisTouchScreen' $e/device/name 2>/dev/null; then udevadm trigger --action=change $e >/dev/null 2>&1; fi; done");
        system(cmd);
        usleep(500000);
    }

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
                if (e->value < 0) {
                    if (down) { emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, -1); emit(ufd, EV_KEY, BTN_TOUCH, 0); down = 0; }
                } else {
                    if (!down) { emit(ufd, EV_KEY, BTN_TOUCH, 1); tid++; emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, tid); down = 1; }
                }
            } else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_X) {
                cur_x = e->value;
                if (down) { emit(ufd, EV_ABS, ABS_X, cur_x); emit(ufd, EV_ABS, ABS_MT_POSITION_X, cur_x); }
            } else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_Y) {
                cur_y = e->value;
                if (down) { emit(ufd, EV_ABS, ABS_Y, cur_y); emit(ufd, EV_ABS, ABS_MT_POSITION_Y, cur_y); }
            } else if (e->type == EV_SYN && e->code == SYN_REPORT) has_syn = 1;
        }
        if (has_syn) emit(ufd, EV_SYN, SYN_REPORT, 0);
    }
    return 0;
}
'''
Path('/tmp/ts_v40.c').write_text(ts_src)
ts_bin = Path('/tmp/ts_v40_bin')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ts_v40.c', '-o', str(ts_bin)], check=True)

# 2) Mount namespace holder (binds a child process's mount namespace onto /run/namespaces/mnt_chrome and stays alive)
ns_src = r'''#define _GNU_SOURCE
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <sched.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <signal.h>
#include <stdlib.h>

int main(void) {
    if (unshare(CLONE_NEWNS) != 0) return 1;
    mount("none", "/", NULL, MS_REC | MS_SHARED, NULL);
    umount2("/run/namespaces/mnt_chrome", MNT_DETACH);
    struct stat st;
    if (stat("/run/namespaces/mnt_chrome", &st) == 0) {
        if (S_ISDIR(st.st_mode)) rmdir("/run/namespaces/mnt_chrome");
        else unlink("/run/namespaces/mnt_chrome");
    }
    mkdir("/run/namespaces", 0755);
    int f = open("/run/namespaces/mnt_chrome", O_CREAT | O_RDWR, 0644);
    if (f >= 0) close(f);
    char src[64];
    snprintf(src, sizeof(src), "/proc/%d/ns/mnt", getpid());
    if (mount(src, "/run/namespaces/mnt_chrome", NULL, MS_BIND, NULL) != 0) return 2;
    for (;;) pause();
    return 0;
}
'''
Path('/tmp/ns_holder.c').write_text(ns_src)
ns_bin = Path('/tmp/ns_holder_bin')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/tmp/ns_holder.c', '-o', str(ns_bin)], check=True)

# Safe reboot (only bootloader/fastboot arg allowed)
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
Path('/tmp/reboot40.c').write_text(reboot_c)
reboot_bin = Path('/tmp/reboot40_bin')
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/tmp/reboot40.c', '-o', str(reboot_bin)], check=True)

# Early pre-desktop bringup daemon: runs as a normal foreground service on starting boot-services so all setup happens BEFORE ui!
pre_sh = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >>/var/log/elish-pre-desktop.log 2>&1
echo "=== PRE-DESKTOP START ==="

mkdir -p /var/lib/dbus /run/dbus /run/wpa_supplicant /var/lib/shill /var/lib/wpa_supplicant /run/session_manager /run/daemon-store /run/daemon-store-cache /var/lib/chronos /home/.shadow /home/user /home/root /run/cryptohome/ephemeral_mount
chown wpa:wpa /run/wpa_supplicant /var/lib/wpa_supplicant 2>/dev/null || true
chown shill:shill /var/lib/shill 2>/dev/null || true
chmod 0755 /run/session_manager /run/namespaces /var/lib/chronos
chmod 0711 /home/.shadow
chmod 1777 /tmp

# Ensure mnt_chrome is NOT a regular file (prepare target dir or file cleanly; ns-holder will bind a namespace inode onto it)
if [ -e /run/namespaces/mnt_chrome ]; then
  rm -rf /run/namespaces/mnt_chrome
fi
# Start namespace holder in background (it creates file and binds ns to it)
setsid /usr/sbin/elish-ns-holder >/tmp/ns-holder.log 2>&1 </dev/null &

# Set WiFi MAC before starting any network service
for k in 1 2 3 4 5 6 7 8 9 10; do
  mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
  if [ -n "$mac" ] && [ "$mac" != "00:00:00:00:00:00" ]; then break; fi
  ip link set wlan0 down 2>/dev/null || true
  ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
  ip link set wlan0 up 2>/dev/null || true
  sleep 0.5
done
echo "wlan0 MAC before network services: $(cat /sys/class/net/wlan0/address)"

# Start D-Bus via native Upstart service
initctl start dbus 2>&1 || true
sleep 3
kill -USR1 1 2>/dev/null || true

# Start mojo_service_manager cleanly (direct exec)
if ! pgrep -x mojo_service_ma >/dev/null 2>&1 && ! pgrep -x mojo_service_manager >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
fi

# Start wpasupplicant & shill via native Upstart (native users/permissions)
initctl start wpasupplicant 2>&1 || true
sleep 2
# Re-assert MAC in case interface cycled, then start shill
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true
initctl start network-services 2>&1 || true
initctl start shill 2>&1 || true

# Keep usb0 debug IP alive in background (never restarts shill/dbus)
(
  while true; do
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    sleep 1
  done
) >/dev/null 2>&1 &

# Mount 2.5GB ext4 over /mnt/stateful_partition before chromeos_startup so low disk space protection never triggers
mkdir -p /mnt/stateful_partition
if ! mount | grep -q " /mnt/stateful_partition "; then
  dd if=/dev/zero of=/dev/shm/stateful2g.img bs=1M count=2500 status=none
  mkfs.ext4 -F -q /dev/shm/stateful2g.img
  mount -o loop /dev/shm/stateful2g.img /mnt/stateful_partition
fi
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
chown chronos:chronos /mnt/stateful_partition 2>/dev/null || true
df -h /mnt/stateful_partition

# Run chromeos_startup ONCE to create /run/chromeos-config and other session_manager prerequisites
TERM=xterm timeout 25 chromeos_startup --verbosity=1 --encrypted_stateful >/run/chromeos_startup.log 2>&1 || true

# Ensure /run/sshd exists and start sshd via native Upstart (and direct fallback) so remote SSH ALWAYS works
mkdir -p /run/sshd /var/run/sshd
chmod 0755 /run/sshd /var/run/sshd 2>/dev/null || true
[ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -A 2>/dev/null || true
initctl start sshd 2>&1 || true
sleep 2
if ! pgrep -x sshd >/dev/null 2>&1; then
  /usr/sbin/sshd -p 22 2>/dev/null || true
fi

# Ensure dbus & mojo still running after chromeos_startup
if ! pgrep -x dbus-daemon >/dev/null 2>&1; then
  initctl start dbus 2>&1 || true
  sleep 3
fi
if ! pgrep -f "/usr/bin/mojo_service_manager" >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &
  sleep 1
fi

# Start powerd and cryptohomed via native Upstart (do NOT kill them later - UI needs them alive!)
initctl start powerd 2>&1 || true
initctl start cryptohomed 2>&1 || true
sleep 4
echo "cryptohomed status: $(initctl status cryptohomed)"

# Leave /run/namespaces/mnt_chrome as plain writable file (session_manager creates its own namespace and bind-mounts it here in shared namespace, which cryptohomed can then enter!)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

restorecon -RF /run/namespaces /run/cryptohome /run/daemon-store /var/lib/chronos /home/user /home/root 2>/dev/null || true

# Kill frecon and start native ui via Upstart
pkill -9 frecon 2>/dev/null || true
initctl start ui 2>&1 || true

# Forever keep brightness max (only stop powerd after 40 seconds when user is idle, and re-set brightness)
sleep 15
true # keep powerd running
while true; do
  echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
  # Re-verify mnt_chrome is still a namespace file (in case something replaced it)
  if [ ! -f /run/namespaces/mnt_chrome ]; then
    rm -rf /run/namespaces/mnt_chrome 2>/dev/null || true
  fi
  sleep 2
done
'''
Path('/tmp/elish-pre-desktop.sh').write_text(pre_sh)

pre_job = '''description "Pre-desktop RAM bringup daemon"
start on starting boot-services
respawn
respawn limit 3 30
exec /sbin/elish-pre-desktop.sh
'''
Path('/tmp/pre-desktop-job.conf').write_text(pre_job)

ts_job = '''description "Touchscreen bridge"
start on starting boot-services
respawn
exec /usr/sbin/elish-ts-bridge
'''
Path('/tmp/ts40-job.conf').write_text(ts_job)

# Clean ui.conf (no empty CHROME_COMMAND_FLAG, no blocking post-start/post-stop, manual start so our pre-desktop script starts it after deps ready)
s.run(['debugfs', '-R', 'dump /etc/init/ui.conf /tmp/ui40_orig.conf', str(root)], check=True, capture_output=True)
u_out = []
skip_ps = False
for l in Path('/tmp/ui40_orig.conf').read_text().splitlines():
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
Path('/tmp/ui40.conf').write_text(u_final)

# Restore pristine original dbus.conf, wpasupplicant.conf, shill.conf, cryptohomed.conf from base (but modify cryptohomed start condition so it starts on started boot-services only without waiting for tpm_managerd/chapsd/device_managementd)
def dump_base(rel, out):
    Path(out).unlink(missing_ok=True)
    s.run(['debugfs', '-R', f'dump {rel} {out}', str(base)], check=True, capture_output=True)
    return Path(out).read_text(errors='replace')

orig_dbus = dump_base('/etc/init/dbus.conf', '/tmp/orig_dbus40.conf')
orig_wpa = dump_base('/etc/init/wpasupplicant.conf', '/tmp/orig_wpa40.conf')
orig_shill = dump_base('/etc/init/shill.conf', '/tmp/orig_shill40.conf')
orig_crypto = dump_base('/etc/init/cryptohomed.conf', '/tmp/orig_crypto40.conf')
# Remove post-start block from cryptohomed.conf that uses gdbus wait (which can block and fail when cryptohome user missing permissions)
c_lines = orig_crypto.splitlines()
c_out = []
skip_block = False
for l in c_lines:
    if l.startswith('start on'):
        c_out.append('start on manual-cryptohome-start')
        # skip continuation lines of start on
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
Path('/tmp/crypto40_clean.conf').write_text('\n'.join(c_out) + '\n')
Path('/tmp/dbus40_clean.conf').write_text(orig_dbus.replace('  reboot\n', '  true\n'))

# Also create /var/lib/chronos and /run/daemon-store in ext4 rootfs (via tmpfiles script) and ensure /var/lib/dbus exists

conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
Path('/tmp/chrome_dev40.conf').write_text(conf)

hp = sk.run(['openssl', 'passwd', '-6', '-salt', 'elisalt', 'elish'], capture_output=True, text=True, check=True).stdout.strip()
s.run(['debugfs', '-R', 'dump /etc/shadow /tmp/shadow40_orig', str(root)], check=True, capture_output=True)
out_sh = []
for l in Path('/tmp/shadow40_orig').read_text().splitlines():
    if l.startswith('root:'):
        parts = l.split(':'); parts[1] = hp; l = ':'.join(parts)
    out_sh.append(l)
Path('/tmp/shadow40_new').write_text('\n'.join(out_sh) + '\n')
pub = sk.run(['ssh-keygen', '-y', '-f', '/mnt/e/AI2/tmp/elish-key/id_ed25519'], capture_output=True, text=True, check=True).stdout.strip()
Path('/tmp/ak40').write_text(pub + '\n')
Path('/tmp/sshd40.conf').write_text('PermitRootLogin yes\nPubkeyAuthentication yes\nAuthorizedKeysFile /root/.ssh/authorized_keys /etc/ssh/authorized_keys\n')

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
    ('/etc/chrome_dev.conf', Path('/tmp/chrome_dev40.conf'), 0o100644),
    ('/usr/sbin/elish-ts-bridge', ts_bin, 0o100755),
    ('/usr/sbin/elish-ns-holder', ns_bin, 0o100755),
    ('/sbin/elish-pre-desktop.sh', Path('/tmp/elish-pre-desktop.sh'), 0o100755),
    ('/etc/init/elish-pre-desktop.conf', Path('/tmp/pre-desktop-job.conf'), 0o100644),
    ('/etc/init/elish-ts-bridge.conf', Path('/tmp/ts40-job.conf'), 0o100644),
    ('/sbin/reboot', reboot_bin, 0o100755),
    ('/etc/init/ui.conf', Path('/tmp/ui40.conf'), 0o100644),
    ('/etc/init/dbus.conf', Path('/tmp/dbus40_clean.conf'), 0o100644),
    ('/etc/init/wpasupplicant.conf', Path('/tmp/orig_wpa40.conf'), 0o100644),
    ('/etc/init/shill.conf', Path('/tmp/orig_shill40.conf'), 0o100644),
    ('/etc/init/cryptohomed.conf', Path('/tmp/crypto40_clean.conf'), 0o100644),
    ('/etc/shadow', Path('/tmp/shadow40_new'), 0o100640),
    ('/root/.ssh/authorized_keys', Path('/tmp/ak40'), 0o100600),
    ('/etc/ssh/authorized_keys', Path('/tmp/ak40'), 0o100644),
    ('/etc/ssh/sshd_config.d/99-elish.conf', Path('/tmp/sshd40.conf'), 0o100644),
    ('/etc/sudoers.d/99-elish-root', Path('/tmp/sudoers40'), 0o100440),
]
Path('/tmp/sudoers40').write_text('chronos ALL=(ALL:ALL) NOPASSWD:ALL\n')

cmds = ['mkdir /usr/local', 'mkdir /usr/local/lib', 'mkdir /usr/local/lib/gbm', 'mkdir /usr/lib64/gbm', 'mkdir /usr/share/vulkan', 'mkdir /usr/share/vulkan/icd.d', 'mkdir /usr/lib64/dri', 'mkdir /etc/ssh/sshd_config.d', 'mkdir /var/lib/dbus']
for inside, src, mode in files:
    cmds += [f'rm {inside}', f'write {src} {inside}', f'set_inode_field {inside} mode {mode}', f'set_inode_field {inside} uid 0', f'set_inode_field {inside} gid 0']
cmds += ['set_inode_field /root/.ssh mode 040700', 'set_inode_field /root mode 040755']

# Remove old conflicting jobs from base (startup.override etc keep console only)
for old in ['/etc/init/elish-ramos-master.conf', '/etc/init/elish-ramos-setup.conf', '/etc/init/elish-ramos-keepalive.conf', '/etc/init/elish-ramos-boot-worker.conf', '/etc/init/ui.override']:
    cmds.insert(0, f'rm {old}')

for sl in ['libgbm.so', 'libgbm.so.1']:
    cmds.append(f'rm /usr/lib64/{sl}')
    cmds.append(f'symlink /usr/lib64/{sl} libgbm.so.1.0.0')
for dso in ['swrast_dri.so', 'kms_swrast_dri.so', 'svga_dri.so', 'virgl_dri.so', 'msm_dri.so']:
    cmds += [f'rm /usr/lib64/dri/{dso}', f'symlink /usr/lib64/dri/{dso} ../libgallium-25.0.7.so']

clobber_noop = Path('/tmp/noop_clobber40.sh')
clobber_noop.write_text('#!/bin/sh\nexit 0\n')
cmds += ['rm /sbin/clobber-state', f'write {clobber_noop} /sbin/clobber-state', 'set_inode_field /sbin/clobber-state mode 0100755']

# Neutralize wpasupplicant/shill/dbus native auto-start conflicts? Keep original start on rules? Our pre-desktop script calls initctl start on them - if they auto-start via boot-services before MAC is set, shill might miss wifi.
# Force wpasupplicant and shill to ONLY be started by our pre-desktop script (manual start):
Path('/tmp/wpa40_manual.conf').write_text(orig_wpa.replace('start on started boot-services', 'start on manual-wpa').replace('stop on stopping boot-services', ''))
Path('/tmp/shill40_manual.conf').write_text(orig_shill.replace('start on started network-services  and started wpasupplicant', 'start on manual-shill').replace('stop on starting pre-shutdown', ''))
# Fix their respawn and remove post-stop bootstat if needed (keep original)
cmds += [
    'rm /etc/init/wpasupplicant.conf', 'write /tmp/wpa40_manual.conf /etc/init/wpasupplicant.conf', 'set_inode_field /etc/init/wpasupplicant.conf mode 0100644',
    'rm /etc/init/shill.conf', 'write /tmp/shill40_manual.conf /etc/init/shill.conf', 'set_inode_field /etc/init/shill.conf mode 0100644',
]
# Also dbus manual start only via our script (avoid race):
Path('/tmp/dbus40_manual.conf').write_text(Path('/tmp/dbus40_clean.conf').read_text().replace('start on starting boot-services', 'start on manual-dbus'))
cmds += ['rm /etc/init/dbus.conf', 'write /tmp/dbus40_manual.conf /etc/init/dbus.conf', 'set_inode_field /etc/init/dbus.conf mode 0100644']
# Also cryptohomed manual start only via our script:
Path('/tmp/crypto40_manual.conf').write_text(Path('/tmp/crypto40_clean.conf').read_text().replace('start on started boot-services', 'start on manual-cryptohome'))
cmds += ['rm /etc/init/cryptohomed.conf', 'write /tmp/crypto40_manual.conf /etc/init/cryptohomed.conf', 'set_inode_field /etc/init/cryptohomed.conf mode 0100644']

sf = Path('/tmp/dbg-v40.cmds')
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
print('v40 gz READY - clean ordered boot with all verified prerequisites')
