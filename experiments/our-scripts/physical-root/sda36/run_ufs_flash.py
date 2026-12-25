import subprocess
import time
import os
import threading
import http.server
import socketserver
from pathlib import Path
import paramiko

fb = r'platform-tools\fastboot.exe'
outdir = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_ufs_flash')
outdir.mkdir(parents=True, exist_ok=True)

# Start server for RAM rootfs (port 8000) so RAM boot environment downloads it and gives us full SSH!
subprocess.run(['powershell', '-NoProfile', '-File', r'E:\AI2\tmp\kill_servers.ps1'], capture_output=True, timeout=20)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(outdir/'server8000.log', 'w'), stderr=open(outdir/'server8000-err.log', 'w'), creationflags=0x08000000)

# Start server for physical rootfs.raw on port 8002
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=r'E:\AI2\tmp\elish-r150-cable\disk-install', **kw)
    def log_message(self, fmt, *args):
        print('HTTP8002:', fmt % args, flush=True)

class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

httpd = S(('0.0.0.0', 8002), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

# Reboot tablet to Fastboot first via fastboot? Check current mode
o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Current fastboot:', o.strip(), flush=True)
if 'fastboot' not in o:
    # Try SSH reboot to fastboot
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=5)
        c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /sbin/reboot bootloader', timeout=3)
    except Exception:
        pass
    for i in range(20):
        time.sleep(2)
        o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
        if 'fastboot' in o:
            break

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ufs-ramos-boot-TEMP-ONLY.img'], check=True, timeout=60)
print('Booted UFS RAM environment. Waiting for SSH...', flush=True)

ps_cmd = (
    "Get-NetAdapter -IncludeHidden -ErrorAction SilentlyContinue | "
    "Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' -and $_.Status -eq 'Up' } | "
    "ForEach-Object { "
    "$has = Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq '10.77.0.22' }; "
    "if (-not $has) { New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null } }"
)

ready = False
for i in range(100):
    time.sleep(5)
    subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], capture_output=True, timeout=20)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        print(f'SSH connected at iter {i}!', flush=True)
        ready = True
        c.close()
        break
    except Exception as e:
        if i % 5 == 0:
            print(f'iter {i} waiting ({type(e).__name__})', flush=True)

if not ready:
    raise SystemExit('SSH never became ready on UFS RAM env')

# Inspect UFS partitions via SSH and write ONLY exact PARTNAME=linux partition
writer_code = r'''import os, glob, fcntl, struct, urllib.request, time, hashlib

print('=== /proc/partitions ===')
print(open('/proc/partitions').read(), flush=True)

# Find UFS block device partition with exact size of linux partition (0x1088700000 bytes)
target_sectors = 0x1088700000 // 512
maj = minr = -1
for d in sorted(glob.glob('/sys/class/block/sd*')):
    name = os.path.basename(d)
    # Check uevent PARTNAME or size
    uev = open(d + '/uevent').read() if os.path.exists(d + '/uevent') else ''
    sec = int(open(d + '/size').read().strip())
    devnum = open(d + '/dev').read().strip()
    if 'PARTNAME=linux' in uev or (name != 'sda' and sec == target_sectors):
        print(f'MATCH physical partition: {name}, sectors={sec}, dev={devnum}, uev={uev.strip()}', flush=True)
        maj, minr = map(int, devnum.split(':'))
        break

if maj < 0:
    # Also scan mmcblk* if UFS enumerated as mmcblk
    for d in sorted(glob.glob('/sys/class/block/mmcblk*')):
        name = os.path.basename(d)
        sec = int(open(d + '/size').read().strip())
        uev = open(d + '/uevent').read()
        if 'PARTNAME=linux' in uev or (sec == target_sectors and 'boot' not in name and 'rpmb' not in name):
            print(f'MATCH mmc partition: {name}, sectors={sec}', flush=True)
            maj, minr = map(int, open(d + '/dev').read().strip().split(':'))
            break

if maj < 0:
    print('FATAL: physical linux partition NOT FOUND on UFS device!', flush=True)
    os.system('dmesg | grep -iE "ufshc|ufs|scsi|sd[a-z]|ata" | tail -n 30')
    os._exit(2)

blk_path = f'/dev/phys_linux_{maj}_{minr}'
if os.path.exists(blk_path):
    os.remove(blk_path)
os.mknod(blk_path, 0o60600, os.makedev(maj, minr))

with open(blk_path, 'rb', buffering=0) as f:
    sz = struct.unpack('Q', fcntl.ioctl(f.fileno(), 0x80081272, b'\0'*8))[0]
print(f'Verified device size via ioctl: {sz} bytes (expected {0x1088700000})', flush=True)
assert sz == 0x1088700000, 'PARTITION SIZE MISMATCH - ABORTING WRITE FOR SAFETY!'

print('Writing physical linux partition from PC HTTP server...', flush=True)
t0 = time.time()
h = hashlib.sha256()
total = 0
with urllib.request.urlopen('http://10.77.0.22:8002/rootfs.raw', timeout=30) as resp:
    with open(blk_path, 'wb', buffering=0) as out:
        while True:
            b = resp.read(4*1024*1024)
            if not b:
                break
            out.write(b)
            h.update(b)
            total += len(b)
        out.flush()
        os.fsync(out.fileno())
os.sync()
print(f'WRITE OK: {total} bytes written in {time.time()-t0:.1f}s, sha256={h.hexdigest()}', flush=True)
'''

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/write_ufs.py', 'w') as f:
    f.write(writer_code)
sftp.close()

_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; python3 /tmp/write_ufs.py', timeout=600)
out = so.read().decode('utf-8', 'replace')
err = se.read().decode('utf-8', 'replace')
print('=== UFS WRITE OUTPUT ===\n' + out, flush=True)
if err:
    print('STDERR:\n' + err[:2000], flush=True)
c.close()
