import paramiko, subprocess, time, os
from pathlib import Path

gz_p = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ram-fydeos-gpt.raw.gz')
print('RAM image gz on E: exists:', gz_p.exists(), 'size:', gz_p.stat().st_size, flush=True)

# Reboot current RAM system via reboot_to_fb_bin
try:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
    sftp = c.open_sftp()
    sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/rfb_cg')
    sftp.chmod('/tmp/rfb_cg', 0o755)
    sftp.close()
    try:
        c.exec_command('/tmp/rfb_cg', timeout=5)
    except Exception:
        pass
    c.close()
except Exception as e:
    print('SSH to current failed (may need manual):', e, flush=True)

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

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(5)

outdir = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_cg_final')
outdir.mkdir(parents=True, exist_ok=True)
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\elish04_serve_ramos.py', '0.0.0.0', '8000'],
    stdout=open(outdir/'server.log', 'w'), stderr=open(outdir/'server-err.log', 'w'), creationflags=0x08000000)
time.sleep(2)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-noreboot-TEMP-ONLY.img'], check=True, timeout=60)
print('Sent clean guest boot image. Waiting for download + auto desktop bringup...', flush=True)

ps1 = r'E:\AI2\tmp\set_rndis_cg_final.ps1'
Path(ps1).write_text("Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object { Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue; New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null }")

for i in range(80):
    time.sleep(5)
    if i % 3 == 0:
        subprocess.run(['powershell', '-NoProfile', '-File', ps1], capture_output=True, timeout=20)
    lc = (outdir/'server.log').read_text(errors='replace')
    last = lc.strip().splitlines()[-1] if lc.strip() else 'empty'
    if i % 5 == 0:
        print(f't={i*5}s server: {last}', flush=True)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, banner_timeout=4, auth_timeout=4, look_for_keys=False, allow_agent=False)
        # Wait until desktop is up (session_manager & chrome running and D-Bus Cryptohome owned)
        _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ps -eo comm | grep -c chrome; pgrep -x session_manager; dbus-send --system --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:org.chromium.Cryptohome 2>/dev/null | grep -c true; mount | grep mnt_chrome', timeout=8)
        out = so.read().decode('utf-8', 'replace')
        print(f'poll {i}:\n{out}', flush=True)
        cc.close()
        # Ready when chrome count >=3 and session_manager exists and Cryptohome D-Bus owned
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        if len(lines) >= 4 and lines[0].isdigit() and int(lines[0]) >= 3 and lines[2] == '1':
            print('CLEAN GUEST DESKTOP AND CRYPTO HOME READY!', flush=True)
            break
    except Exception:
        pass
