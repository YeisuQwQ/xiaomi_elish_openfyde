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
print('OrangeFox sent. Waiting for ADB...', flush=True)

for i in range(25):
    time.sleep(3)
    d = subprocess.run([adb, 'devices'], capture_output=True, text=True).stdout
    if 'YOUR_SERIAL\trecovery' in d or 'YOUR_SERIAL\tdevice' in d:
        print(f'ADB online at {(i+1)*3}s', flush=True)
        break
else:
    raise SystemExit('ADB never online')

# Do NOT mount anything else first; immediately dump pstore via exec-out before recovery writes to ramoops!
for name in ['console-ramoops-0', 'pmsg-ramoops-0']:
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', f'cat /sys/fs/pstore/{name}'], capture_output=True, timeout=30)
    out_p = Path(f'E:/AI2/tmp/738real_{name}.bin')
    out_p.write_bytes(r.stdout)
    print(f'Saved {name}: {len(r.stdout)} bytes', flush=True)
