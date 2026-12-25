from pathlib import Path
import subprocess as s, os, tarfile

c_src = Path('/mnt/e/AI2/tmp/rndis_up_738.c').read_text()
if '#include <sys/stat.h>' not in c_src:
    c_src = c_src.replace('#include <sys/mount.h>', '#include <sys/mount.h>\n#include <sys/stat.h>')
Path('/mnt/e/AI2/tmp/rndis_up_738.c').write_text(c_src)
s.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/rndis_up_738.c', '-o', '/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/elish-rndis-up'], check=True)
print('RNDIS helper built OK')

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')
env = {**os.environ, 'LC_ALL': 'C'}
inst_base = Path('/tmp/k738-mods-clean')
if inst_base.exists():
    import shutil
    shutil.rmtree(inst_base)
s.run(['make', 'ARCH=arm64', 'INSTALL_MOD_PATH=' + str(inst_base), 'modules_install'], cwd=SRC, env=env, check=True, stdout=s.DEVNULL, stderr=s.DEVNULL, timeout=300)
krel_dir = inst_base/'lib/modules/7.3.8-elish-arm64+'
# Note: modules_install strips .ko (or uses .ko.zst? Default modules_install with zstd compressed -> keep both .ko and .ko.zst? kernel modprobe reads .ko.zst if CONFIG_MODULE_COMPRESS_ZSTD=y! Check if kernel supports zstd module decompression!)
cfg = (SRC/'.config').read_text()
print('MODULE_COMPRESS:', [l for l in cfg.splitlines() if 'MODULE_COMPRESS' in l])

# Pack ALL modules (whether .ko or .ko.zst) into tar.gz
out_tar = Path('/mnt/e/AI2/tmp/elish-r150-cable/ufs-modules-738/modules-738-full.tar.gz')
with tarfile.open(out_tar, 'w:gz') as tf:
    tf.add(krel_dir, arcname='7.3.8-elish-arm64+')
print('Packed full modules tar:', out_tar, out_tar.stat().st_size)

# Write Upstart job file into mod dir for copying to physical rootfs /etc/init/elish-usbnet.conf
upstart_job = '''description "Elish USB RNDIS recovery and WiFi MAC"
start on started boot-services
respawn
respawn limit 5 30

exec /bin/sh -c '
  export PATH=/usr/bin:/bin:/usr/sbin:/sbin
  /usr/local/sbin/elish-rndis-up || true
  for i in 1 2 3 4 5 6 7 8 9 10; do
    mac=$(cat /sys/class/net/wlan0/address 2>/dev/null || echo "")
    if [ -n "$mac" ] && [ "$mac" != "00:00:00:00:00:00" ]; then break; fi
    ip link set wlan0 down 2>/dev/null || true
    ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
    sleep 1
  done
  ip link set wlan0 up 2>/dev/null || true

  mkdir -p /run/sshd
  chmod 0755 /run/sshd
  if ! pgrep -x sshd >/dev/null; then
    /usr/sbin/sshd -p 22 -o PermitRootLogin=yes -o PasswordAuthentication=yes 2>/dev/null || true
  fi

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
print('All 7.3.8 disk payload files ready')
