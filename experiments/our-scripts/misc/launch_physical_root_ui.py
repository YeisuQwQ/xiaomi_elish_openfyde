import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Copy current working libgbm/dri_gbm/libgallium from running RAM system into physical root /newroot
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /usr/lib64/libgbm.so.1* /usr/lib64/gbm/dri_gbm.so /usr/lib64/libgallium* 2>&1
# Copy verified working libs from RAM root into physical root:
cp -fL /usr/lib64/libgbm.so.1.0.0 /newroot/usr/lib64/libgbm.so.1.0.0 2>&1
rm -f /newroot/usr/lib64/libgbm.so.1 /newroot/usr/lib64/libgbm.so
ln -s libgbm.so.1.0.0 /newroot/usr/lib64/libgbm.so.1
ln -s libgbm.so.1.0.0 /newroot/usr/lib64/libgbm.so

mkdir -p /newroot/usr/lib64/gbm /newroot/usr/local/lib/gbm /newroot/usr/lib64/dri
cp -fL /usr/lib64/gbm/dri_gbm.so /newroot/usr/lib64/gbm/dri_gbm.so
cp -f /usr/lib64/gbm/dri_gbm.so /newroot/usr/local/lib/gbm/dri_gbm.so
if [ -f /usr/lib64/libgallium-25.0.7.so ]; then
  cp -fL /usr/lib64/libgallium-25.0.7.so /newroot/usr/lib64/libgallium-25.0.7.so
fi
for dso in swrast_dri.so kms_swrast_dri.so svga_dri.so virgl_dri.so msm_dri.so; do
  rm -f /newroot/usr/lib64/dri/$dso
  ln -s ../libgallium-25.0.7.so /newroot/usr/lib64/dri/$dso
done

# Disable powerd auto-suspend: configure powerd to not suspend on idle and keep powerd out of ui dependency or set lid open
mkdir -p /newroot/var/lib/power_manager
# Write powerd prefs: disable_idle_suspend, use_lid_control? ChromeOS powerd prefs files are key=value files
printf 'false\n' > /newroot/var/lib/power_manager/disable_idle_suspend 2>/dev/null || true
# Actually in ChromeOS powerd, `disable_idle_suspend` pref=true means DISABLE idle suspend! So value = true!
printf 'true\n' > /newroot/var/lib/power_manager/disable_idle_suspend
printf 'true\n' > /newroot/var/lib/power_manager/ignore_external_display_for_suspend 2>/dev/null || true

# Write clean ui.conf on physical root (uses proven session_manager command without empty CHROME_COMMAND_FLAG)
cat > /newroot/etc/init/ui.conf <<'EOF'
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

exec minijail0 -i --no-default-runtime-environment \
  -u session_manager -g session_manager -c "all=ep" -B 3 -- \
  /sbin/session_manager \
  >"${UI_LOG_DIR}/${UI_LOG_FILE}" 2>&1
EOF

# Write clean chrome_dev.conf on physical root
cat > /newroot/etc/chrome_dev.conf <<'EOF'
!--use-gl
!--use-angle
!--disable-gpu-compositing
--use-gl=angle
--use-angle=gl-egl
--ignore-gpu-blocklist
--no-sandbox
--disable-gpu-sandbox
--disable-seccomp-filter-sandbox
--use-first-display-as-internal
--touch-events=enabled
--enable-oobe-test-api
--remote-debugging-port=9229
--enable-logging=stderr
GBM_BACKENDS_PATH=/usr/lib64/gbm
LD_LIBRARY_PATH=/usr/lib64
EOF
rm -f /newroot/etc/init/ui.override

# Write clean cryptohomed.conf without TPM post-start hang
python3 - <<'PY'
import re
p = '/newroot/etc/init/cryptohomed.conf'
t = open(p).read()
t = re.sub(r'start on started boot-services(?:\s*\\\s*and started [^\n]+)*', 'start on manual-cryptohome', t)
t = re.sub(r'post-start script.*?end script\n', '', t, flags=re.S)
t = t.replace('stop on hwsec-stop-clients-signal\n', '')
open(p, 'w').write(t)
for f in ['dbus.conf', 'wpasupplicant.conf', 'shill.conf']:
    pp = '/newroot/etc/init/' + f
    try:
        tt = open(pp).read()
        tt = re.sub(r'^start on .*$', 'start on manual-' + f, tt, flags=re.M)
        open(pp, 'w').write(tt)
    except Exception:
        pass
PY

# Copy touch bridge binary from RAM system (proven latest) into physical root
cp -f /usr/sbin/elish-ts-bridge /newroot/usr/sbin/elish-ts-bridge 2>/dev/null || true
chmod 755 /newroot/usr/sbin/elish-ts-bridge

# Copy root shadow/password from RAM system so password 'elish' works inside physical root!
cp -f /etc/shadow /newroot/etc/shadow
mkdir -p /newroot/root/.ssh
cp -f /root/.ssh/authorized_keys /newroot/root/.ssh/authorized_keys 2>/dev/null || true
chmod 700 /newroot/root/.ssh
chmod 600 /newroot/root/.ssh/authorized_keys 2>/dev/null || true

# Now run UI and services INSIDE physical root via chroot (with physical /newroot mounts bound for /dev /proc /sys /run)! 
# Why chroot instead of pivot_root? Because chroot keeps our RAM USB-network & SSH daemon (PID outside chroot) 100% untouched on usb0 10.77.0.1!
# So we SSH to RAM outer system (on USB), and all FydeOS services + cryptohome + Chrome run on the REAL ext4 physical partition /newroot!
mount --bind /dev /newroot/dev
mount --bind /dev/pts /newroot/dev/pts
mount --bind /proc /newroot/proc
mount --bind /sys /newroot/sys
mount --bind /sys/kernel/debug /newroot/sys/kernel/debug 2>/dev/null || true
# Bind /run ONLY after creating sockets? Better: don't bind /run so physical root has its own clean /run for cryptohome namespaces and sockets!
# BUT Chrome needs GPU firmware from /lib/firmware (already in /newroot) and ath11k modules from /lib/modules (already in /newroot)

# Kill RAM system's ui/chrome to avoid competing for GPU
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
pkill -9 frecon 2>/dev/null || true

sync
echo "PHYSICAL ROOT CHROOT READY"
'''
_, so, _ = c.exec_command(cmd, timeout=30)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
