import subprocess
import time
import os
import threading
import http.server
import socketserver
import paramiko
from pathlib import Path

# HTTP server for rootfs.raw on port 8002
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

ps_cmd = (
    "Get-NetAdapter -IncludeHidden -ErrorAction SilentlyContinue | "
    "Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' -and $_.Status -eq 'Up' } | "
    "ForEach-Object { "
    "$has = Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq '10.77.0.22' }; "
    "if (-not $has) { New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null } }"
)

ready = False
for i in range(120):
    time.sleep(5)
    subprocess.run(['powershell', '-NoProfile', '-Command', ps_cmd], capture_output=True, timeout=20)
    try:
        logc = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_modufs\server.log').read_text(errors='replace')
        if 'COMPLETE' in logc and i % 6 == 0:
            print('RAM download:', logc.splitlines()[-1], flush=True)
    except Exception:
        pass
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        print(f'SSH CONNECTED at iter {i}!', flush=True)
        ready = True
        c.close()
        break
    except Exception as e:
        if i % 6 == 0:
            print(f'iter {i} waiting ({type(e).__name__})', flush=True)

if not ready:
    raise SystemExit('SSH did not become ready')

# Upload 3 UFS kernel modules via SFTP
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ufs-modules'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(os.path.join(mdir, name), f'/tmp/{name}')
sftp.close()
print('Uploaded 3 UFS modules to tablet.', flush=True)

loader_code = r'''import subprocess, time, os

def run(cmd):
    r = subprocess.run(['sh', '-c', cmd], capture_output=True, text=True, timeout=30)
    return (r.stdout + r.stderr).strip()

log = open('/tmp/ufs_load.log', 'w')
def pr(m):
    log.write(m + '\n'); log.flush()

pr('insmod ufshcd-core: ' + run('insmod /tmp/ufshcd-core.ko'))
time.sleep(1)
pr('insmod ufshcd-pltfrm: ' + run('insmod /tmp/ufshcd-pltfrm.ko'))
time.sleep(1)
pr('insmod ufs-qcom: ' + run('insmod /tmp/ufs-qcom.ko'))
time.sleep(5)
pr('=== dmesg UFS last 30 lines ===')
pr(run('dmesg | tail -n 40'))
pr('=== /proc/partitions ===')
pr(run('cat /proc/partitions'))
'''
with c.open_sftp() as sftp:
    with sftp.file('/tmp/load_ufs.py', 'w') as f:
        f.write(loader_code)
_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; python3 /tmp/load_ufs.py; cat /tmp/ufs_load.log', timeout=40)
print('=== UFS MODULE LOAD RESULT ===\n' + so.read().decode('utf-8', 'replace'), flush=True)
c.close()
