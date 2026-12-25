import subprocess, time

adb = r'platform-tools\adb.exe'
fb = r'platform-tools\fastboot.exe'

# Reboot OrangeFox via adb into bootloader
r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, text=True, timeout=15)
print('adb reboot bootloader:', r.stdout, r.stderr, flush=True)

for i in range(25):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        break
else:
    raise SystemExit('Did not reach Fastboot from OrangeFox!')

# Reset ABL via fastboot reboot bootloader to guarantee clean load
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=30)
time.sleep(7)

img = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-PACFIX-DISK-BOOT.img'
r = subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', img], capture_output=True, text=True, timeout=60)
print('BOOT OUT:', r.stdout, r.stderr, flush=True)

# Monitor for USB RNDIS (our early elish-usbnet job runs on starting pre-startup!) and SSH
ps1 = r'E:\AI2\tmp\check_rndis_pacfix.ps1'
open(ps1, 'w').write("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

import paramiko
for i in range(60):
    time.sleep(5)
    subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    if i in (1, 4, 8, 16, 30):
        ofb = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
        rnd = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\\VID_1209*' } | Select-Object -ExpandProperty Status"], capture_output=True, text=True).stdout.strip()
        print(f't={(i+1)*5}s fastboot="{ofb.strip()}" RNDIS_status="{rnd}"', flush=True)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=3, banner_timeout=3, auth_timeout=3, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; uname -a; mount | grep -E " / |sda36" | head -n 5; ps -eo pid,comm | grep -E "session_manager|chrome|shill|cryptohomed" | head -n 10; cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2', timeout=10)
        print('SUCCESS! SSH INTO 7.3.8 PHYSICAL DISK OS:\n' + so.read().decode('utf-8', 'replace'), flush=True)
        c.close()
        break
    except Exception as e:
        if i % 6 == 0:
            print(f'waiting SSH t={(i+1)*5}s ({type(e).__name__})', flush=True)
