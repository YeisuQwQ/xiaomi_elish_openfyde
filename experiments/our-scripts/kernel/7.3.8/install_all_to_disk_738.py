import time, subprocess, paramiko, os
from pathlib import Path

logp = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_prep_disk738\server.log')
ps1 = r'E:\AI2\tmp\set_rndis_ip_738.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(90):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    lc = logp.read_text(errors='replace')
    last = lc.strip().splitlines()[-1] if lc.strip() else 'empty'
    if i % 5 == 0:
        print(f't={i*5}s server: {last}', flush=True)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        print(f'SSH ONLINE at t={i*5}s!', flush=True)
        break
    except Exception:
        pass
else:
    raise SystemExit('SSH never became ready')

# Upload modules tar and overlay configs via SFTP to tablet /tmp
sftp = c.open_sftp()
print('Uploading modules-738-uncompressed.tar.gz (12MB) via SFTP...', flush=True)
sftp.put(r'E:\AI2\tmp\elish-r150-cable\ufs-modules-738\modules-738-uncompressed.tar.gz', '/tmp/modules-738.tar.gz')
print('Uploading overlay-configs.tar.gz...', flush=True)
sftp.put(r'E:\AI2\tmp\elish-r150-cable\ufs-modules-738\overlay-configs.tar.gz', '/tmp/overlay-configs.tar.gz')
sftp.close()

# Mount physical sda36 and install everything with outputs written to /tmp/install_res.txt
script = r'''#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
exec >/tmp/install_res.txt 2>&1

echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
mkdir -p /mnt/diskroot
if ! mount | grep -q " on /mnt/diskroot "; then
  mount /dev/sda36 /mnt/diskroot
fi
echo "mounted /dev/sda36 rc=$?"
mount | grep /mnt/diskroot

# 1. Install 7.3.8 modules into /lib/modules/
tar -xzf /tmp/modules-738.tar.gz -C /mnt/diskroot/lib/modules/
echo "modules unpack rc=$?"
ls -d /mnt/diskroot/lib/modules/7.3.8-elish-arm64+
find /mnt/diskroot/lib/modules/7.3.8-elish-arm64+ -name "ath11k*.ko" | head -n 5

# 2. Install overlay configs
tar -xzf /tmp/overlay-configs.tar.gz -C /mnt/diskroot/
chmod 755 /mnt/diskroot/usr/local/sbin/elish-rndis-up
echo "configs unpack rc=$?"

# 3. Copy Mesa GBM libraries from RAM root (already proven working with 0x5505!) into physical root
ls -la /usr/lib64/libgbm.so.1.0.0 /usr/lib64/gbm/dri_gbm.so
mkdir -p /mnt/diskroot/usr/lib64/gbm /mnt/diskroot/usr/lib64/dri /mnt/diskroot/usr/local/lib/gbm
cp -fL /usr/lib64/libgbm.so.1.0.0 /mnt/diskroot/usr/lib64/libgbm.so.1.0.0.real_tmp
rm -f /mnt/diskroot/usr/lib64/libgbm.so.1.0.0
mv /mnt/diskroot/usr/lib64/libgbm.so.1.0.0.real_tmp /mnt/diskroot/usr/lib64/libgbm.so.1.0.0
chmod 755 /mnt/diskroot/usr/lib64/libgbm.so.1.0.0
ln -sf libgbm.so.1.0.0 /mnt/diskroot/usr/lib64/libgbm.so.1
ln -sf libgbm.so.1.0.0 /mnt/diskroot/usr/lib64/libgbm.so

cp -fL /usr/lib64/gbm/dri_gbm.so /mnt/diskroot/usr/lib64/gbm/dri_gbm.so
cp -fL /usr/lib64/gbm/dri_gbm.so /mnt/diskroot/usr/local/lib/gbm/dri_gbm.so
if [ -f /usr/lib64/libgallium-25.0.7.so ]; then
  cp -fL /usr/lib64/libgallium-25.0.7.so /mnt/diskroot/usr/lib64/libgallium-25.0.7.so
fi
for dso in swrast_dri.so kms_swrast_dri.so svga_dri.so virgl_dri.so msm_dri.so; do
  rm -f /mnt/diskroot/usr/lib64/dri/$dso
  ln -sf ../libgallium-25.0.7.so /mnt/diskroot/usr/lib64/dri/$dso
done

# Copy EGL/GLESv2 from RAM root too if they are mesa (check symlink target not libminigbm)
ls -la /usr/lib64/libEGL.so.1.0.0 /usr/lib64/libGLESv2.so.2.0.0 2>/dev/null
cp -fL /usr/lib64/libEGL.so.1.0.0 /mnt/diskroot/usr/lib64/libEGL.so.1.0.0 2>/dev/null || true
cp -fL /usr/lib64/libGLESv2.so.2.0.0 /mnt/diskroot/usr/lib64/libGLESv2.so.2.0.0 2>/dev/null || true

# Copy touch bridge binary (latest working)
cp -fL /usr/sbin/elish-ts-bridge /mnt/diskroot/usr/sbin/elish-ts-bridge
chmod 755 /mnt/diskroot/usr/sbin/elish-ts-bridge

# Set root shadow to 'elish' and authorized_keys from RAM root
cp -f /etc/shadow /mnt/diskroot/etc/shadow
mkdir -p /mnt/diskroot/root/.ssh
cp -f /root/.ssh/authorized_keys /mnt/diskroot/root/.ssh/authorized_keys 2>/dev/null || true
chmod 700 /mnt/diskroot/root/.ssh
chmod 600 /mnt/diskroot/root/.ssh/authorized_keys 2>/dev/null || true

# Ensure /etc/init/dbus.conf, wpasupplicant.conf, shill.conf, cryptohomed.conf can start normally (remove manual-start overrides if our earlier build left them)
# In disk rootfs we originally kept native dbus.conf, modified cryptohomed.conf to start on started boot-services (good!)
grep "^start on" /mnt/diskroot/etc/init/dbus.conf /mnt/diskroot/etc/init/shill.conf /mnt/diskroot/etc/init/wpasupplicant.conf /mnt/diskroot/etc/init/cryptohomed.conf

# Ensure /sbin/init is original Upstart (not our test wrapper)
if [ -f /mnt/diskroot/sbin/init.real ]; then
  mv -f /mnt/diskroot/sbin/init.real /mnt/diskroot/sbin/init
fi
ls -la /mnt/diskroot/sbin/init /mnt/diskroot/usr/lib64/libgbm.so.1 /mnt/diskroot/usr/lib64/libgbm.so.1.0.0

# Disable clobber-state to avoid any wipe attempts
printf '#!/bin/sh\nexit 0\n' > /mnt/diskroot/sbin/clobber-state
chmod 755 /mnt/diskroot/sbin/clobber-state

sync
echo "ALL_DISK_INSTALL_COMPLETE"
'''

sftp = c.open_sftp()
with sftp.file('/tmp/install_to_disk.sh', 'w') as f:
    f.write(script)
sftp.chmod('/tmp/install_to_disk.sh', 0o755)
sftp.close()

_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/install_to_disk.sh </dev/null >/dev/null 2>&1', timeout=120)
ch_so.read()
c.close()

# Read result in a fresh connection
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/install_res.txt', timeout=15)
print('=== INSTALL RESULT ===\n' + so.read().decode('utf-8', 'replace'), flush=True)
c2.close()
