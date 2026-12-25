import subprocess, time, paramiko, os
from pathlib import Path

adb = r'platform-tools\adb.exe'
fb = r'platform-tools\fastboot.exe'

# Reboot OrangeFox to bootloader
subprocess.run([adb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=15)
for i in range(25):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        break
else:
    raise SystemExit('Did not reach Fastboot')

# Reset ABL via fastboot reboot bootloader
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(5)

# Start HTTP server on port 8000 for RAM download
outdir = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_738_working')
outdir.mkdir(parents=True, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(outdir/'server.log', 'w'), stderr=open(outdir/'server-err.log', 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-RAM-WORKING.img'], check=True, timeout=60)
print('Sent 7.3.8 WORKING RAM env boot image! Waiting for download & SSH...', flush=True)

ps1 = r'E:\AI2\tmp\set_rndis_738w.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(80):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    lc = (outdir/'server.log').read_text(errors='replace')
    last = lc.strip().splitlines()[-1] if lc.strip() else 'empty'
    if i % 4 == 0:
        print(f't={i*5}s server: {last}', flush=True)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; uname -a; ls -la /sys/class/block/sda36/; cat /proc/partitions | head -n 20; ps -eo comm | grep -E "chrome|session_manager" | head -n 5', timeout=10)
        print('SUCCESS! SSH INTO 7.3.8 KERNEL WORKING:\n' + so.read().decode('utf-8', 'replace'), flush=True)
        c.close()
        break
    except Exception:
        pass
