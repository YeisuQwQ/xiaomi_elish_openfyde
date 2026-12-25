import time, subprocess, paramiko, os
from pathlib import Path

logp = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_flash_738_disk\server.log')
ps1 = r'E:\AI2\tmp\set_rndis_ip_flash738.ps1'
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

# Upload exact UFS modules for 7.3.0-elish-arm64+ and cw3 writer binary
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ufs-modules-exact'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(os.path.join(mdir, name), '/tmp/' + name)
sftp.put(r'E:\AI2\tmp\cw3_bin', '/tmp/cw3')
sftp.chmod('/tmp/cw3', 0o755)
sftp.close()

# Load UFS modules, set power control = on, create /dev/sda36 node via mdev or python (no mount!)
load_cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
insmod /tmp/ufshcd-core.ko
insmod /tmp/ufshcd-pltfrm.ko
insmod /tmp/ufs-qcom.ko
sleep 6
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8
mdev -s
ls -la /dev/sda36
cat /sys/block/sda36/size 2>/dev/null
'''
_, so, _ = c.exec_command(load_cmd, timeout=30)
print('UFS LOAD RESULT:\n' + so.read().decode('utf-8', 'replace'), flush=True)
c.close()

# Verify port 8005 HTTP server is still running on Windows; restart if needed
import urllib.request
try:
    r = urllib.request.urlopen('http://10.77.0.22:8005/rootfs', timeout=3)
    print('8005 server alive:', r.status, flush=True)
    r.close()
except Exception:
    print('Restarting 8005 server...', flush=True)
    subprocess.Popen(['python', r'E:\AI2\tmp\serve_wsl_rootfs_8005.py'], creationflags=0x08000000, stdout=open(r'E:\AI2\tmp\srv8005b.log', 'w'), stderr=open(r'E:\AI2\tmp\srv8005b-err.log', 'w'))
    time.sleep(2)

# Launch /tmp/cw3 in background cleanly via python fork+setsid with closed stdio
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
# Also launch a UFS keep-awake loop in background to prevent any suspend during 4GB write
launch_py = (
    'import subprocess, os\n'
    'open("/tmp/cw3_progress.txt","w").write("LAUNCHING\\n")\n'
    'f = open("/tmp/cw3_stdout.txt","w")\n'
    'subprocess.Popen(["/tmp/cw3"], stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)\n'
    'k = open("/tmp/keepawake.log","w")\n'
    'subprocess.Popen(["/bin/sh","-c","while true; do echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null; sleep 1; done"], stdin=subprocess.DEVNULL, stdout=k, stderr=k, start_new_session=True)\n'
)
_, so2, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; python3 -c ' + repr(launch_py).replace("'", '"') if False else 'true', timeout=5)
so2.read()
# Simpler: write launch script via sftp and execute with full redirection
sftp2 = c2.open_sftp()
with sftp2.file('/tmp/launch_cw3.sh', 'w') as f:
    f.write('#!/bin/sh\n/tmp/cw3 >/tmp/cw3_stdout.txt 2>&1 </dev/null &\n(while true; do echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null; sleep 1; done) >/dev/null 2>&1 </dev/null &\nexit 0\n')
sftp2.chmod('/tmp/launch_cw3.sh', 0o755)
sftp2.close()

# Exec with stdin closed and channel read timeout 5s (background children have fds redirected to files so stdout closes immediately)
_, so3, _ = c2.exec_command('sh /tmp/launch_cw3.sh', timeout=5)
try:
    print('launcher out:', so3.read().decode(), flush=True)
except Exception as e:
    print('launcher read timeout (fine):', type(e).__name__, flush=True)
c2.close()

for t in range(120):
    time.sleep(5)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, look_for_keys=False, allow_agent=False)
        sftp = cc.open_sftp()
        txt = ''
        try: txt = sftp.file('/tmp/cw3_progress.txt').read().decode()
        except Exception: pass
        sftp.close(); cc.close()
        last = txt.strip().splitlines()[-1] if txt.strip() else '(starting)'
        print(f'[{t*5+5}s] {last}', flush=True)
        if 'SUCCESS ALL 4GB' in txt or 'ERR' in txt:
            print('=== DISK FLASH 738 COMPLETE ===\n' + txt, flush=True)
            break
    except Exception as e:
        print(f't={t} poll err ({type(e).__name__})', flush=True)
