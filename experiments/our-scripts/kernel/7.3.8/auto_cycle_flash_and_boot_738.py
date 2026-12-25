import subprocess, time, os, threading, paramiko
from pathlib import Path

fb = r'platform-tools\fastboot.exe'

# 1. Check if tablet is in Fastboot; if not, force manual power cycle instruction if needed.
o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Initial fastboot devices:', o.strip(), flush=True)
if 'fastboot' not in o:
    raise SystemExit('Tablet is currently booted into disk 7.3.8 (not fastboot and no USB net). Need user to power cycle to Fastboot once!')

# Start HTTP server for RAM env on port 8000
outdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_cycle738'
os.makedirs(outdir, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(os.path.join(outdir, 'server.log'), 'w'), stderr=open(os.path.join(outdir, 'server-err.log'), 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=30)
time.sleep(6)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ufs-modusb-ready-TEMP-ONLY.img'], check=True, timeout=60)
print('Booted UFS RAM carrier. Waiting for SSH...', flush=True)

ps1 = r'E:\AI2\tmp\set_rndis_c738.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(80):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=3, banner_timeout=3, auth_timeout=3, look_for_keys=False, allow_agent=False)
        print(f'SSH online at t={i*5}s', flush=True)
        break
    except Exception:
        pass
else:
    raise SystemExit('RAM carrier SSH never came online')

# Ensure HTTP server 8005 (serving WSL rootfs.ext4 with Range) is running
import urllib.request
try:
    r = urllib.request.urlopen('http://10.77.0.22:8005/rootfs', timeout=4)
    r.close()
    print('8005 server alive', flush=True)
except Exception:
    subprocess.Popen(['python', r'E:\AI2\tmp\serve_wsl_rootfs_8005.py'], creationflags=0x08000000)
    time.sleep(3)

# Upload UFS modules and cw3 writer, load UFS in thread-safe way
sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ufs-modules-exact'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    sftp.put(os.path.join(mdir, name), '/tmp/' + name)
sftp.put(r'E:\AI2\tmp\cw3_bin', '/tmp/cw3_flash_final')
sftp.chmod('/tmp/cw3_flash_final', 0o755)
sftp.close()

_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; insmod /tmp/ufshcd-core.ko; insmod /tmp/ufshcd-pltfrm.ko; insmod /tmp/ufs-qcom.ko; sleep 5; echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control; ls -la /dev/sda36', timeout=25)
print('sda36 check:', so.read().decode(), flush=True)
c.close()

# Run writer synchronously in background thread and poll via separate sessions
def writer_thread():
    cc = paramiko.SSHClient()
    cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cc.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
    _, so_w, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/cw3_flash_final', timeout=600)
    so_w.read()
    cc.close()

wt = threading.Thread(target=writer_thread, daemon=True)
wt.start()

for i in range(80):
    time.sleep(5)
    cc = paramiko.SSHClient()
    cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cc.connect('10.77.0.1', username='root', password='<password>', timeout=5, look_for_keys=False, allow_agent=False)
    sftp = cc.open_sftp()
    txt = ''
    try: txt = sftp.file('/tmp/cw3_progress.txt').read().decode()
    except Exception: pass
    sftp.close(); cc.close()
    last = txt.strip().splitlines()[-1] if txt.strip() else '(starting)'
    if i % 4 == 0 or 'SUCCESS' in txt:
        print(f'[{i*5+5}s] {last}', flush=True)
    if 'SUCCESS ALL 4GB' in txt:
        print('DISK WRITE SUCCESS!', flush=True)
        break

# Now automatically reboot to Fastboot from carrier and boot 7.3.8 physical disk!
cc = paramiko.SSHClient()
cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
cc.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = cc.open_sftp()
sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_cycle')
sftp.chmod('/tmp/rfb_cycle', 0o755)
sftp.close()
try:
    cc.exec_command('/tmp/rfb_cycle', timeout=5)
except Exception:
    pass
cc.close()

for i in range(25):
    time.sleep(2)
    ofb = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in ofb:
        print('Back in Fastboot, resetting ABL and booting 7.3.8 physical disk...', flush=True)
        break

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=30)
time.sleep(6)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-DISK-FINAL-boot.img'], check=True, timeout=60)
print('BOOTED 7.3.8 PHYSICAL DISK IMAGE! Now watching for Early USB RNDIS + SSH (should come up within ~30s)...', flush=True)

for i in range(40):
    time.sleep(5)
    subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    ofb = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in ofb:
        print('PANIC DETECTED: returned to fastboot!', flush=True)
        break
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; uname -a; mount | head -n 5; ps -eo pid,comm | grep -E "session_manager|chrome|dbus|powerd|cryptohomed|shill" | head -n 15; cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2', timeout=10)
        print('SSH INTO 7.3.8 PHYSICAL DISK SUCCEEDED!\n' + so.read().decode('utf-8', 'replace'), flush=True)
        cc.close()
        break
    except Exception as e:
        if i % 4 == 0:
            print(f'waiting disk SSH t={(i+1)*5}s ({type(e).__name__})', flush=True)
