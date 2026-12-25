import subprocess
import time
import os
import paramiko
from pathlib import Path

fb = r'platform-tools\fastboot.exe'
o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Fastboot check:', o.strip(), flush=True)
if 'fastboot' not in o:
    raise SystemExit('Not in Fastboot')

outdir = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_modufs_ok')
outdir.mkdir(parents=True, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True, timeout=20)
time.sleep(2)

subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(outdir/'server.log', 'w'), stderr=open(outdir/'server-err.log', 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ufs-modusb-ready-TEMP-ONLY.img'], check=True, timeout=60)
print('Boot image sent. Waiting for RAM download + SSH...', flush=True)

ps1 = r'E:\AI2\tmp\set_rndis_ip2.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(80):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    try:
        lc = (outdir/'server.log').read_text(errors='replace')
        last = lc.strip().splitlines()[-1] if lc.strip() else 'empty'
        if i % 4 == 0:
            print(f't={i*5}s server: {last}', flush=True)
    except Exception:
        pass
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=3, banner_timeout=3, auth_timeout=3, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /sys/firmware/devicetree/base/soc@0/ufshc@1d84000/status; echo ""; uname -r', timeout=6)
        out = so.read().decode('utf-8', 'replace')
        print(f'SSH OK at t={i*5}s: {out.strip()}', flush=True)
        c.close()

        # Load exact UFS modules now via script uploaded via SFTP
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
        sftp = c.open_sftp()
        mdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ufs-modules-exact'
        for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
            sftp.put(os.path.join(mdir, name), '/tmp/' + name)
        sftp.close()

        loader = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
insmod /tmp/ufshcd-core.ko 2>&1; echo "core=$?"
insmod /tmp/ufshcd-pltfrm.ko 2>&1; echo "pltfrm=$?"
insmod /tmp/ufs-qcom.ko 2>&1; echo "qcom=$?"
sleep 6
cat /proc/partitions
echo "=== UFS DMESG ==="
dmesg | grep -iE "ufshc|ufshcd|ufs-qcom|scsi|sd[a-z]|part" | tail -n 40
'''
        _, so2, _ = c.exec_command(loader, timeout=30)
        print('=== UFS MODULE LOAD OUTPUT ===\n' + so2.read().decode('utf-8', 'replace'), flush=True)
        c.close()
        break
    except Exception as e:
        if i % 8 == 0:
            print(f'  ssh waiting ({type(e).__name__})', flush=True)
