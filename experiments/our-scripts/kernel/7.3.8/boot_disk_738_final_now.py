import paramiko, subprocess, time

# 1. Remote reboot to Fastboot
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_disk738')
sftp.chmod('/tmp/rfb_disk738', 0o755)
sftp.close()
try:
    c.exec_command('/tmp/rfb_disk738', timeout=5)
except Exception:
    pass
c.close()

fb = r'platform-tools\fastboot.exe'
in_fb = False
for i in range(25):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        in_fb = True
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        break
if not in_fb:
    raise SystemExit('Did not reach Fastboot automatically')

# 2. Reset ABL state via fastboot reboot bootloader (crucial to avoid Load Error)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=30)
time.sleep(7)

# 3. Boot 7.3.8 physical disk image (mounts PARTLABEL=linux which is /dev/sda36)
img = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-DISK-FINAL-boot.img'
r = subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', img], capture_output=True, text=True, timeout=60)
print('BOOT STDOUT:', r.stdout, 'STDERR:', r.stderr, flush=True)

# 4. Monitor for USB RNDIS recovery adapter & SSH on 10.77.0.1 (our elish-usbnet job runs on physical disk at boot-services and starts RNDIS + sshd!)
ps1 = r'E:\AI2\tmp\keep_rndis_ip_disk738.ps1'
open(ps1, 'w').write("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(60):
    time.sleep(5)
    if i % 2 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    # Check fastboot presence (if returned to fastboot = kernel panic!)
    ofb = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if i in (2, 6, 12, 20):
        print(f't={(i+1)*5}s fastboot_devices="{ofb.strip()}"', flush=True)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=3, banner_timeout=3, auth_timeout=3, look_for_keys=False, allow_agent=False)
        _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; uname -a; mount | grep -E " / |sda36" | head -n 5; ps -eo comm | grep -E "session_manager|chrome" | head -n 5', timeout=8)
        print('SSH INTO PHYSICAL DISK OS SUCCESS!\n' + so.read().decode(), flush=True)
        cc.close()
        break
    except Exception as e:
        if i % 6 == 0:
            print(f't={(i+1)*5}s waiting for disk OS SSH ({type(e).__name__})', flush=True)
