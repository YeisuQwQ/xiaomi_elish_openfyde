import paramiko, subprocess, time, os

# 1. Upload reboot_to_fb_bin to tablet and run it
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_clean')
sftp.chmod('/tmp/rfb_clean', 0o755)
sftp.close()
try:
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/rfb_clean', timeout=6)
    print('rfb output:', so.read().decode())
except Exception as e:
    print('rfb exec exception (rebooting):', type(e).__name__)
c.close()

fb = r'platform-tools\fastboot.exe'
in_fb = False
for i in range(20):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        in_fb = True
        print(f'Back in Fastboot after {(i+1)*2}s', flush=True)
        break

if not in_fb:
    raise SystemExit('Did not reach Fastboot automatically - need manual keys')

# Reset ABL state with fastboot reboot bootloader then boot UFS module-enabled RAM kernel
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=30)
time.sleep(6)

outdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_flash_738_disk'
os.makedirs(outdir, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(os.path.join(outdir, 'server.log'), 'w'), stderr=open(os.path.join(outdir, 'server-err.log'), 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ufs-modusb-ready-TEMP-ONLY.img'], check=True, timeout=60)
print('Booted UFS-module RAM environment (with DTB UFS enabled).', flush=True)
