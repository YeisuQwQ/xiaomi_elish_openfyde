import subprocess
import time
import os
import threading
import http.server
import socketserver
import paramiko

fb = r'platform-tools\fastboot.exe'
outdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_ufs_auto'
os.makedirs(outdir, exist_ok=True)

print('Waiting for Fastboot...', flush=True)
while True:
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o and 'YOUR_SERIAL' in o:
        print('Fastboot detected!', flush=True)
        break
    time.sleep(3)

# Kill old servers cleanly via powershell file
open(r'E:\AI2\tmp\kill_servers2.ps1', 'w').write("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' -or $_.CommandLine -like '*serve_for_dd.py*' -or $_.CommandLine -like '*watch_fb_and_flash.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }")
subprocess.run(['powershell', '-NoProfile', '-File', r'E:\AI2\tmp\kill_servers2.ps1'], capture_output=True, timeout=20)
time.sleep(2)

subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(os.path.join(outdir, 'server8000.log'), 'w'), stderr=open(os.path.join(outdir, 'server8000-err.log'), 'w'), creationflags=0x08000000)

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

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ufs-ramos-boot-TEMP-ONLY.img'], check=True, timeout=60)
print('Booted UFS RAM environment, waiting for SSH...', flush=True)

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
    raise SystemExit('SSH never became ready')

# First run an inspection and write to /tmp log, then poll its status file so paramiko never times out on a long stream
writer_code = r'''import os, glob, fcntl, struct, urllib.request, time, hashlib, sys

log = open('/tmp/ufs_flash_result.log', 'w')
def pr(m):
    log.write(m + '\n')
    log.flush()

pr('=== /proc/partitions ===')
pr(open('/proc/partitions').read())

target_sectors = 0x1088700000 // 512
maj = minr = -1
found_name = ''
# Find UFS controller host devices (look for ufshc driver parent directory!)
for d in sorted(glob.glob('/sys/class/block/sd*')):
    name = os.path.basename(d)
    # Follow realpath to ensure it belongs to UFS controller (1d84000.ufshc), NOT loop or USB mass storage!
    real = os.path.realpath(d)
    pr(f'block candidate {name}: path={real} size={open(d+"/size").read().strip()}')
    uev = open(d + '/uevent').read() if os.path.exists(d + '/uevent') else ''
    sec = int(open(d + '/size').read().strip())
    devnum = open(d + '/dev').read().strip()
    if ('1d84000' in real or 'ufshc' in real.lower() or 'ufs' in real.lower()) and (('PARTNAME=linux' in uev) or (name != 'sda' and sec == target_sectors)):
        pr(f'MATCH physical UFS linux partition: {name}, sectors={sec}, dev={devnum}')
        maj, minr = map(int, devnum.split(':'))
        found_name = name
        break

if maj < 0:
    pr('FATAL: physical UFS linux partition NOT FOUND! dmesg tail:')
    os.system('dmesg | tail -n 40 >> /tmp/ufs_flash_result.log')
    pr('FLASH_FAILED_NO_DEVICE')
    sys.exit(2)

blk_path = f'/dev/phys_linux_{maj}_{minr}'
if os.path.exists(blk_path):
    os.remove(blk_path)
os.mknod(blk_path, 0o60600, os.makedev(maj, minr))

with open(blk_path, 'rb', buffering=0) as f:
    sz = struct.unpack('Q', fcntl.ioctl(f.fileno(), 0x80081272, b'\0'*8))[0]
pr(f'Verified device {found_name} size via ioctl: {sz} bytes (expected {0x1088700000})')
if sz != 0x1088700000:
    pr('FATAL SIZE MISMATCH - ABORTED')
    sys.exit(3)

pr('Starting download & raw write...')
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
            if total % (512*1024*1024) == 0:
                pr(f'written {total/1024/1024/1024:.2f} GiB in {time.time()-t0:.1f}s')
        out.flush()
        os.fsync(out.fileno())
os.sync()
pr(f'FLASH_OK bytes={total} seconds={time.time()-t0:.1f} sha256={h.hexdigest()}')
'''

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/write_ufs_bg.py', 'w') as f:
    f.write(writer_code)
sftp.close()

# Launch detached and poll log via separate exec sessions
c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; setsid python3 /tmp/write_ufs_bg.py >/dev/null 2>&1 < /dev/null &', timeout=5)
c.close()

for t in range(120):
    time.sleep(5)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=5, look_for_keys=False, allow_agent=False)
        _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/ufs_flash_result.log 2>/dev/null', timeout=8)
        txt = so.read().decode('utf-8', 'replace')
        cc.close()
        lines = txt.strip().splitlines()
        if lines:
            print(f'[t={t*5+5}s] LAST LINE: {lines[-1][:200]}', flush=True)
        if 'FLASH_OK' in txt or 'FLASH_FAILED' in txt or 'FATAL' in txt:
            print('=== FULL RESULT ===\n' + txt, flush=True)
            break
    except Exception as e:
        print(f't={t} poll err: {type(e).__name__}', flush=True)
