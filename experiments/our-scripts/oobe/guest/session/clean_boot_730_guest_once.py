import paramiko, subprocess, time, os
from pathlib import Path

# 1. Remote reboot current RAM system to Fastboot using proven reboot_to_fb_bin
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_guest_clean')
sftp.chmod('/tmp/rfb_guest_clean', 0o755)
sftp.close()
try:
    c.exec_command('/tmp/rfb_guest_clean', timeout=5)
except Exception:
    pass
c.close()

fb = r'platform-tools\fastboot.exe'
for i in range(20):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        break
else:
    raise SystemExit('Did not reach Fastboot')

# 2. Reset ABL via fastboot reboot bootloader then boot proven RAM image
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(5)

outdir = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_730_clean_guest')
outdir.mkdir(parents=True, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(outdir/'server.log', 'w'), stderr=open(outdir/'server-err.log', 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-noreboot-TEMP-ONLY.img'], check=True, timeout=60)
print('Booted clean 7.3.0 RAM image. Waiting for SSH...', flush=True)

ps1 = r'E:\AI2\tmp\set_rndis_cg730.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(80):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    lc = (outdir/'server.log').read_text(errors='replace')
    last = lc.strip().splitlines()[-1] if lc.strip() else 'empty'
    if i % 5 == 0:
        print(f't={i*5}s server: {last}', flush=True)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        print(f'SSH ONLINE at t={i*5}s!', flush=True)
        cc.close()
        break
    except Exception:
        pass
else:
    raise SystemExit('SSH never came online')

# 3. Clean one-shot bringup on a completely fresh RAM system:
# Stop master interference, mount 3.5GB stateful BEFORE cryptohomed starts, start cryptohomed via native Upstart job (so D-Bus policy & name are 100% clean, only ONE instance), start ui via native Upstart without -i in minijail!
prep = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >/tmp/prep_guest_clean.log 2>&1
set -x

# Stop interfering custom master jobs BEFORE ui starts
initctl stop elish-master41 2>/dev/null || true
initctl stop elish-chrome-debug 2>/dev/null || true
initctl stop ui 2>/dev/null || true
killall -9 session_manager chrome 2>/dev/null || true

# Mount 3.5GB sparse ext4 on /mnt/stateful_partition BEFORE starting cryptohomed (so cryptohomed sees >3GB free disk!)
mkdir -p /run/statefs
truncate -s 3500M /run/statefs/s.img
mkfs.ext4 -F -q /run/statefs/s.img
mount -o loop /run/statefs/s.img /mnt/stateful_partition
mkdir -p /mnt/stateful_partition/var /mnt/stateful_partition/home /mnt/stateful_partition/unencrypted
chown -R chronos:chronos /mnt/stateful_partition 2>/dev/null || true
chown root:root /mnt/stateful_partition
chmod 0711 /mnt/stateful_partition

# Ensure WiFi MAC set
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Generate /run/chromeos-config via chromeos_startup (it will mount /var and /home/chronos on our 3.5GB stateful!)
timeout 15 chromeos_startup --verbosity=1 --encrypted_stateful >/tmp/cs_clean.log 2>&1 || true
cat /tmp/cs_clean.log | tail -n 15
df -h /mnt/stateful_partition /var /home/chronos

# Ensure mnt_chrome is plain file NOT bind-mounted (session_manager itself unshares & bind-mounts its own namespace into it; so session_manager MUST be visible to cryptohomed's mount namespace -> NO `-i` flag!)
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
mkdir -p /run/namespaces
touch /run/namespaces/mnt_chrome
chmod 666 /run/namespaces/mnt_chrome

# Write clean ui.conf WITHOUT -i flag on minijail0 (critical fix!) and clean exec
cat > /etc/init/ui.conf <<'EOF'
description "User Interface"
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

exec minijail0 -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

# Ensure cryptohomed.conf clean: start manual, NO post-start blocking, NO minijail -i (use its native minijail config or plain)
python3 - <<'PY'
import re
p = '/etc/init/cryptohomed.conf'
t = open(p).read()
# Print first 40 lines to log for inspection
open('/tmp/orig_cryptohomed_head.txt', 'w').write('\n'.join(t.splitlines()[:40]))
PY
cat /tmp/orig_cryptohomed_head.txt

# Start cryptohomed via native Upstart job ONCE (clean D-Bus service registration, no duplicate!)
initctl reload-configuration 2>/dev/null || true
initctl status dbus | grep -q running || initctl start dbus
initctl start cryptohomed 2>&1 || true
sleep 5
initctl status cryptohomed
# Check D-Bus has org.chromium.Cryptohome:
dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.Cryptohome 2>&1 | tail -n 2

# Ensure powerd and mojo running (via initctl or direct, single instance)
initctl start powerd 2>/dev/null || true
ls /run/mojo/service_manager.sock 2>/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo_c.log 2>&1 </dev/null &)
sleep 2

# Touch bridge ensure single clean instance & udev rules
initctl stop elish-ts-bridge 2>/dev/null || true
sleep 1
initctl start elish-ts-bridge 2>/dev/null || true
sleep 2
udevadm control --reload-rules 2>/dev/null || true

# Start ui via native Upstart with clean minijail (no -i)
pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl start ui 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

echo "=== FINAL PRE-LOGIN STATE ==="
ps -eo pid,args | grep cryptohomed | grep -v grep
mount | grep mnt_chrome
df -h /mnt/stateful_partition
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
cc = paramiko.SSHClient()
cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
cc.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
sftp = cc.open_sftp()
with sftp.file('/tmp/prep_guest_clean.sh', 'w') as f:
    f.write(prep)
sftp.chmod('/tmp/prep_guest_clean.sh', 0o755)
sftp.close()

_, ch_so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/prep_guest_clean.sh </dev/null >/dev/null 2>&1', timeout=90)
try:
    ch_so.read()
except Exception:
    pass
cc.close()

time.sleep(3)
cc2 = paramiko.SSHClient()
cc2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
cc2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
_, so, _ = cc2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 45 /tmp/prep_guest_clean.log', timeout=15)
print('=== PREP RESULT ===\n' + so.read().decode('utf-8', 'replace'), flush=True)
cc2.close()
