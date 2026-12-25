from datetime import datetime
from pathlib import Path
import re
import subprocess as sp
import time

root = Path(r'E:\AI2\tmp')
out = root / ('elish-disk-recovery-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
out.mkdir()
serial = 'YOUR_SERIAL'
fb = [r'platform-tools\fastboot.exe', '-s', serial]
adb = [r'platform-tools\adb.exe', '-s', serial]

def run(args, limit=8, check=True):
    r = sp.run(args, stdout=sp.PIPE, stderr=sp.PIPE, timeout=limit)
    if check and r.returncode:
        raise RuntimeError((r.stdout + r.stderr).decode('utf-8', 'replace').strip())
    return r

def shell(line, limit=8, check=True):
    return run(adb + ['shell', '-T', line], limit, check).stdout.decode('utf-8', 'replace')

assert any(line.split()[:2] == [serial, 'fastboot'] for line in run(fb + ['devices', '-l']).stdout.decode().splitlines())
boot = run(fb + ['boot', r'recovery.img'], 25)
print(boot.stderr.decode('utf-8', 'replace').strip(), flush=True)
for i in range(16):
    state = run(adb + ['get-state'], 3, False).stdout.strip()
    if state in (b'device', b'recovery'):
        break
    time.sleep(1.5)
else:
    raise SystemExit('No recovery ADB after temporary boot')
print(f'Recovery ADB: {state.decode()}; report: {out}', flush=True)
for name in shell('ls -1 /sys/fs/pstore', check=False).split():
    if not re.fullmatch(r'(console|pmsg|dmesg)-ramoops-\d+', name):
        continue
    dst = out / name
    result = run(adb + ['pull', '/sys/fs/pstore/' + name, str(dst)], check=False)
    if result.returncode:
        print(f'Could not read {name}: {result.stderr.decode(errors="replace").strip()}')
        continue
    data = dst.read_bytes()
    versions = list(dict.fromkeys(re.findall(rb'Linux version ([^\s]+)', data)))
    print(f'{name}: {len(data)} bytes; kernel versions: ' + ', '.join(v.decode(errors='replace') for v in versions), flush=True)

inspect = r'''
set -eu
p=/dev/block/sda36
m=/tmp/elish-disk-ro
cat /sys/class/block/sda36/uevent
n=$(cat /sys/class/block/sda36/size)
printf 'sectors=%s\n' "$n"
[ "$n" = 138688512 ]
if ! grep -qx PARTNAME=linux /sys/class/block/sda36/uevent; then
    [ "$(readlink -f /dev/block/by-name/linux)" = "$p" ] || [ "$(readlink -f /dev/block/bootdevice/by-name/linux)" = "$p" ]
fi
mkdir -p "$m"
if awk -v d="$p" '$1==d {found=1} END {exit !found}' /proc/mounts; then
    printf 'sda36 already mounted; stop\n'
    exit 2
fi
mount -t ext4 -o ro,noload,nosuid,nodev,noexec "$p" "$m"
awk -v m="$m" '$2==m{ print; valid=($1=="/dev/block/sda36" && $4 ~ /^ro(,|$)/) } END{exit !valid}' /proc/mounts
stat -c 'type=%F bytes=%s target=%n' "$m/sbin/init" "$m/sbin/init.upstart" "$m/sbin/elish-direct-init"
ls -ld "$m/init" "$m/sbin/init" "$m/sbin/init.upstart" "$m/var/log" "$m/etc/init" "$m/usr/local/sbin/elish-rndis-up" "$m/lib/modules" "$m/lib/firmware/ath11k/QCA6390/hw2.0" 2>/dev/null || true
ls -l "$m/lib/modules" "$m/var/log" "$m/var/log/ui" 2>/dev/null || true
df -k "$m"
'''
report = shell(inspect, check=False)
(out / 'partition-status.txt').write_text(report, encoding='utf-8')
print(report, flush=True)
if '/dev/block/sda36 /tmp/elish-disk-ro ext4 ro,' not in report:
    raise SystemExit('Read-only verification failed; no filesystem changes requested')
try:
    for name in ('etc/fstab', 'etc/init/startup.conf', 'etc/init/ui.conf', 'etc/init/elish-usbnet.conf', 'sbin/elish-direct-init'):
        result = run(adb + ['pull', '/tmp/elish-disk-ro/' + name, str(out / Path(name).name)], check=False)
        if not result.returncode:
            print(f'Saved {name}', flush=True)
finally:
    shell('umount /tmp/elish-disk-ro')
print('Read-only Linux mount closed; tablet remains in Recovery.', flush=True)
