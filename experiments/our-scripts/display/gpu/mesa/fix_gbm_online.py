import paramiko
import subprocess as s
from pathlib import Path

# Read built Mesa artifacts from WSL
bdir = '/home/yeisu/chromaos-port/gpu-usermode-r150/build-mesa'
files = {
    '/tmp/mesa_libgbm.so.1.0.0': f'{bdir}/src/gbm/libgbm.so.1.0.0',
    '/tmp/mesa_dri_gbm.so': f'{bdir}/src/gbm/backends/dri/dri_gbm.so',
    '/tmp/mesa_libgallium.so': f'{bdir}/src/gallium/targets/dri/libgallium-25.0.7.so',
}

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=30):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

o, e = run('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount -o remount,rw /; ls -la /usr/lib64/gbm /usr/local/lib/gbm /usr/lib64/libgbm* /usr/lib64/libgallium* 2>&1')
print('BEFORE:\n', o)

# Fetch bytes from WSL and write via SFTP
for local_tmp, wsl_path in files.items():
    data = s.run(['wsl.exe', '-d', 'Debian', '--', 'cat', wsl_path], capture_output=True, timeout=60).stdout
    print(f'{wsl_path}: got {len(data)} bytes')
    with c.open_sftp() as sftp:
        with sftp.file(local_tmp, 'wb') as f:
            f.write(data)
        sftp.chmod(local_tmp, 0o755)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
mount -o remount,rw / || true
mkdir -p /usr/lib64/gbm /usr/local/lib/gbm
# Replace atomically via mv/cp
cp /tmp/mesa_libgbm.so.1.0.0 /usr/lib64/libgbm.so.1.0.0.new && cp /usr/lib64/libgbm.so.1.0.0.new /usr/lib64/libgbm.so.1.0.0
cp /tmp/mesa_dri_gbm.so /usr/lib64/gbm/dri_gbm.so.new && cp /usr/lib64/gbm/dri_gbm.so.new /usr/lib64/gbm/dri_gbm.so
cp /tmp/mesa_dri_gbm.so /usr/local/lib/gbm/dri_gbm.so
cp /tmp/mesa_libgallium.so /usr/lib64/libgallium-25.0.7.so.new && cp /usr/lib64/libgallium-25.0.7.so.new /usr/lib64/libgallium-25.0.7.so

ln -sf libgbm.so.1.0.0 /usr/lib64/libgbm.so.1
ln -sf libgbm.so.1.0.0 /usr/lib64/libgbm.so
mkdir -p /usr/lib64/dri
for dso in swrast_dri.so kms_swrast_dri.so svga_dri.so virgl_dri.so msm_dri.so; do
  ln -sf ../libgallium-25.0.7.so /usr/lib64/dri/$dso
done
sync
ls -la /usr/lib64/gbm /usr/lib64/libgbm*
# Ensure mojo_service_manager is running
if ! pgrep -x mojo_service_manager >/dev/null; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_run.log 2>&1 </dev/null &
  sleep 2
fi
initctl start cryptohomed 2>/dev/null || true
initctl start powerd 2>/dev/null || true
sleep 2
pkill -9 frecon 2>/dev/null || true
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 2
rm -f /var/log/ui/ui.LATEST
initctl start ui
sleep 12
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl stop powerd 2>/dev/null || true
initctl status ui
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "fb=|allocated by" | head -n 8
grep -E "screen_manager|Test-modeset|Modeset|Matched|Unmatched|Failed" /var/log/ui/ui.LATEST | grep -v "Method call" | head -n 20
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 4
'''
o, e = run(cmd, t=60)
print('AFTER:\n', o)
if e:
    print('STDERR:', e[:300])
c.close()
