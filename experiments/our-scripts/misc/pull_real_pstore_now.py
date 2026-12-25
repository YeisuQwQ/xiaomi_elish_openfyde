import subprocess, time
from pathlib import Path

fb = r'platform-tools\fastboot.exe'
adb = r'platform-tools\adb.exe'

o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Fastboot:', o.strip(), flush=True)
if 'fastboot' not in o:
    raise SystemExit('Not in Fastboot')

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(4)
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'recovery.img'], check=True, timeout=60)
print('OrangeFox booted. Waiting for ADB...', flush=True)

for i in range(25):
    time.sleep(3)
    d = subprocess.run([adb, 'devices'], capture_output=True, text=True).stdout
    if 'YOUR_SERIAL\trecovery' in d or 'YOUR_SERIAL\tdevice' in d:
        print(f'ADB online at {(i+1)*3}s', flush=True)
        break
else:
    raise SystemExit('ADB never online')

# List /sys/fs/pstore files immediately before anything touches pstore
ls_out = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'ls -la /sys/fs/pstore/'], capture_output=True, timeout=15).stdout.decode()
print('pstore ls:\n' + ls_out, flush=True)

for fname in ls_out.splitlines():
    parts = fname.split()
    if parts and parts[-1].endswith('-0') or parts and 'ramoops' in parts[-1]:
        fn = parts[-1]
        r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', f'cat /sys/fs/pstore/{fn}'], capture_output=True, timeout=30)
        out_p = Path(f'E:/AI2/tmp/real7_{fn}.bin')
        out_p.write_bytes(r.stdout)
        print(f'Saved {fn}: {len(r.stdout)} bytes', flush=True)
