from pathlib import Path
import subprocess as s
import os, hashlib, gzip

# 1. Compile static touch bridge binary
cc = 'aarch64-linux-gnu-gcc'
bin_out = Path('/tmp/ts_bridge_auto_static')
s.run([cc, '-static', '-O2', '-w', '/mnt/e/AI2/tmp/ts_bridge_auto.c', '-o', str(bin_out)], check=True)
print('static bridge size', bin_out.stat().st_size)

# 2. Mount rootfs.ext4 rw and install bridge + Upstart job + clean chrome_dev.conf
d = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
root = d/'rootfs.ext4'
disk = d/'ram-fydeos-gpt.raw'
m = Path('/tmp/edit-root-v27')
m.mkdir(parents=True, exist_ok=True)
r = s.run(['mount', '-o', 'rw,loop', str(root), str(m)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stderr

import shutil
shutil.copyfile(bin_out, m/'usr/sbin/elish-ts-bridge')
os.chmod(m/'usr/sbin/elish-ts-bridge', 0o755)

# Upstart job: normal respawn service (NO task!), starts on starting boot-services so touch device exists before ui
job = '''description "Touchscreen compatibility bridge"
author "elish"
start on starting boot-services
respawn
console none
pre-start exec chmod 666 /dev/uinput
exec /usr/sbin/elish-ts-bridge
'''
(m/'etc/init/elish-ts-bridge.conf').write_text(job)

# Clean chrome_dev.conf with oobe test api for controlled advancement (no --oobe-skip-to-login which triggers reboot)
conf = '\n'.join([
    '!--use-gl', '!--use-angle', '!--disable-gpu-compositing',
    '--use-gl=angle', '--use-angle=gl-egl', '--ignore-gpu-blocklist',
    '--no-sandbox', '--disable-gpu-sandbox', '--disable-seccomp-filter-sandbox',
    '--use-first-display-as-internal', '--touch-events=enabled',
    '--enable-oobe-test-api',
    '--remote-debugging-port=9229', '--enable-logging=stderr',
    'GBM_BACKENDS_PATH=/usr/lib64/gbm', 'LD_LIBRARY_PATH=/usr/lib64'
]) + '\n'
(m/'etc/chrome_dev.conf').write_text(conf)

# Restore original clean ui.conf (in case our in-memory copy ever got baked in; original in ext4 should be clean)
if (m/'etc/init/ui.conf.bak').exists():
    shutil.copyfile(m/'etc/init/ui.conf.bak', m/'etc/init/ui.conf')

# Also pre-create .oobe_completed? Leave uncreated so wizard logic is consistent, we will advance via UI clicks.
# Also add wlan0 MAC persistence rule for WiFi
(m/'etc/udev/rules.d/99-elish-wifi-mac.rules').write_text('SUBSYSTEM=="net", ACTION=="add", KERNEL=="wlan0", RUN+="/bin/sh -c \'ip link set dev wlan0 address 02:11:22:33:44:55; ip link set wlan0 up\'"\n')

s.run(['sync'], check=True)
s.run(['umount', str(m)], check=True)
r = s.run(['e2fsck', '-fy', str(root)], capture_output=True, text=True, timeout=600)
print('e2fsck rc', r.returncode)

# Write into disk raw and compress directly to E:
with disk.open('r+b') as out:
    out.seek(528384 * 512)
    with root.open('rb') as inp:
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
print('gz v27 size', tmp_gz.stat().st_size, 'sha ok', hm.hexdigest() == hd and tot == disk.stat().st_size)
assert hm.hexdigest() == hd and tot == disk.stat().st_size
tmp_gz.replace('/mnt/e/AI2/tmp/elish-r150-cable/ramos-hw/ram-fydeos-gpt.raw.gz')
print('serve gz v27 READY with built-in touch bridge')
