import subprocess, time
from pathlib import Path

adb = r'platform-tools\adb.exe'
fb = r'platform-tools\fastboot.exe'
out_p = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-AUTO-35S-LOG-BOOT.img'

# Check current state: is OrangeFox ADB connected or fastboot connected?
print('ADB devices:', subprocess.run([adb, 'devices'], capture_output=True, text=True).stdout.strip(), flush=True)
print('Fastboot devices:', subprocess.run([fb, 'devices'], capture_output=True, text=True).stdout.strip(), flush=True)

if 'YOUR_SERIAL' in subprocess.run([adb, 'devices'], capture_output=True, text=True).stdout:
    subprocess.run([adb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=15)
    for i in range(25):
        time.sleep(2)
        if 'fastboot' in subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout:
            break

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(5)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', out_p], check=True, timeout=60)
print('Booted auto-35s reboot capture kernel. Waiting for automatic return to Fastboot...', flush=True)

in_fb = False
for i in range(45):
    time.sleep(2)
    if 'fastboot' in subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout:
        print(f'Automatically returned to Fastboot!', flush=True)
        in_fb = True
        break
if not in_fb:
    print('Kernel did NOT auto-return to Fastboot within 90s!', flush=True)
    raise SystemExit(1)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(4)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'recovery.img'], check=True, timeout=60)

for i in range(25):
    time.sleep(3)
    if 'YOUR_SERIAL' in subprocess.run([adb, 'devices'], capture_output=True, text=True).stdout:
        print(f'OrangeFox ADB online at {(i+1)*3}s', flush=True)
        break

ls_out = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'ls /sys/fs/pstore/'], capture_output=True, timeout=15).stdout.decode().split()
print('pstore files:', ls_out, flush=True)
for fn in ls_out:
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', f'cat /sys/fs/pstore/{fn}'], capture_output=True, timeout=30)
    op = Path(f'E:/AI2/tmp/auto738_{fn}.txt')
    op.write_bytes(r.stdout)
    print(f'Saved {fn}: {len(r.stdout)} bytes', flush=True)
    if 'console' in fn and len(r.stdout) > 100:
        lines = r.stdout.decode('utf-8', 'replace').splitlines()
        print('=== FIRST 8 LINES ===')
        print('\n'.join(lines[:8]))
        print('=== LAST 120 LINES OF KERNEL LOG ===')
        print('\n'.join(lines[-120:]))
