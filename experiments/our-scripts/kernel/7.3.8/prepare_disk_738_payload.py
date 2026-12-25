from pathlib import Path
import subprocess as s, os, hashlib

# Check 7.3.8 modules built earlier (ath11k.ko, ath11k_pci.ko, pwrseq, etc.)
SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
ath_ko = list((SRC/'drivers/net/wireless/ath').rglob('*.ko'))
print('Built ath11k modules:', [p.name for p in ath_ko])

# Copy WiFi + crypto + dm modules needed for cryptohome from 7.3.8 into a single tar.gz
import tarfile
out_tar = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/modules-full-738.tar.gz')
inst = Path('/tmp/k738-mods-install')/'lib/modules/7.3.8-elish-arm64+'
if inst.exists():
    with tarfile.open(out_tar, 'w:gz') as tf:
        tf.add(inst, arcname='7.3.8-elish-arm64+')
    print('Full 7.3.8 modules archive size:', out_tar.stat().st_size)
else:
    print('inst dir missing! Running modules_install...')
    env = {**os.environ, 'LC_ALL': 'C'}
    s.run(['make', 'ARCH=arm64', 'INSTALL_MOD_PATH=/tmp/k738-mods-install', 'modules_install'], cwd=SRC, env=env, check=True, timeout=300)
    with tarfile.open(out_tar, 'w:gz') as tf:
        tf.add(inst, arcname='7.3.8-elish-arm64+')

# Build a static C USB-RNDIS bringup helper binary that runs inside physical rootfs to bring up RNDIS via configfs
# This binary is 100% self-contained (no shared lib deps), so it runs regardless of chroot mount state!
rndis_c = r'''#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>

static int wf(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return -1;
    int r = write(fd, v, strlen(v));
    close(fd);
    return r;
}
static void md(const char *p) { mkdir(p, 0755); }

int main(void) {
    mkdir("/sys/kernel/config", 0755);
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);

    const char *b = "/sys/kernel/config/usb_gadget/elishnet";
    md(b);
    wf("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wf("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0xef");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "4");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "1");
    md("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "ELISHRNDIS1");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishRAM");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishRNDIS");
    md("/sys/kernel/config/usb_gadget/elishnet/configs/c.1");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "0xFA");
    md("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "RNDIS");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/use", "1");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/b_vendor_code", "0xcd");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/qw_sign", "MSFT100");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/compatible_id", "RNDIS");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id", "5162001");
    symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    md("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wf("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb");

    sleep(3);
    int sfd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr)); strncpy(ifr.ifr_name, "usb0", IFNAMSIZ-1);
    struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
    sin->sin_family = AF_INET;
    inet_pton(AF_INET, "10.77.0.1", &sin->sin_addr);
    ioctl(sfd, SIOCSIFADDR, &ifr);
    inet_pton(AF_INET, "255.255.255.0", &sin->sin_addr);
    ioctl(sfd, SIOCSIFNETMASK, &ifr);
    ioctl(sfd, SIOCGIFFLAGS, &ifr);
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    ioctl(sfd, SIOCSIFFLAGS, &ifr);
    close(sfd);
    return 0;
}
'''
Path('/mnt/e/AI2/tmp/rndis_up_738.c').write_text(rndis_c)
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/rndis_up_738.c', '-o', '/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/elish-rndis-up'], check=True)
print('Static RNDIS helper compiled OK')

# Create Upstart job text that runs on physical rootfs after boot-services to:
# 1) bring up USB RNDIS & start sshd (from physical rootfs /usr/sbin/sshd with proper host keys)
# 2) load WiFi modules & set MAC (only if WiFi module not builtin)
# 3) keep UFS awake & brightness max, NEVER reboot or kill shill
upstart_job = '''description "Elish USB RNDIS recovery and WiFi MAC"
start on started boot-services
respawn
respawn limit 5 30

exec /bin/sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  /usr/local/sbin/elish-rndis-up || true
  # Set WiFi MAC if wlan0 present and all zero
  for i in 1 2 3 4 5 6 7 8 9 10; do
    mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
    if [ -n "$mac" ] && [ "$mac" != "00:00:00:00:00:00" ]; then break; fi
    ip link set wlan0 down 2>/dev/null || true
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    sleep 1
  done
  ip link set wlan0 up 2>/dev/null || true

  # Ensure sshd runs
  mkdir -p /run/sshd
  chmod 0755 /run/sshd
  if ! pgrep -x sshd >/dev/null; then
    /usr/sbin/sshd -p 22 -o PermitRootLogin=yes -o PasswordAuthentication=yes 2>/dev/null || true
  fi

  # Keep UFS awake and brightness at max in this daemon loop
  while true; do
    echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
    echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true
    echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness 2>/dev/null || true
    ip link set usb0 up 2>/dev/null || true
    ip addr add 10.77.0.1/24 dev usb0 2>/dev/null || true
    sleep 2
  done
'
'''
Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/elish-usbnet.conf').write_text(upstart_job)
print('Upstart recovery job prepared')
