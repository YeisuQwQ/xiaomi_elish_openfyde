import subprocess
import re
from pathlib import Path

adb = r'platform-tools\adb.exe'

def sh_raw(cmd):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'shell', cmd], capture_output=True, timeout=30)
    return r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')

# Pull console-ramoops-0 using adb exec-out cat (clean binary stream, no PTY CR mangling)
out_file = Path(r'E:\AI2\tmp\console-ramoops-738.txt')
p = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'cat /sys/fs/pstore/console-ramoops-0'], capture_output=True, timeout=30)
out_file.write_bytes(p.stdout)
print('Pulled console-ramoops bytes:', len(p.stdout), flush=True)
txt = out_file.read_text('utf-8', 'replace')

lines = txt.splitlines()
print('Total lines:', len(lines), flush=True)
print('=== LAST 60 LINES ===')
print('\n'.join(lines[-60:]))

print('=== KEY ERRORS (panic/fatal/mount/error/do_el0_undef/sigsegv) ===')
keys = ['panic', 'FATAL', 'chromeos_startup', 'PrepareGuest', 'do_el0_undef', 'SError', 'Unhandled fault', 'segfault', 'Failed to mount', 'mount.*failed', 'boot-services', 'session_manager']
matched = []
for l in lines:
    for k in keys:
        if re.search(k, l, re.I):
            matched.append(l)
            break
print(f'Matched {len(matched)} key lines; showing last 120:')
print('\n'.join(matched[-120:]))

# Also read physical partition /var/log/ui & startup log
sh_out = sh_raw('mount -o ro /dev/block/sda36 /tmp/lp2 2>/dev/null || true; ls -lt /tmp/lp2/var/log/; ls -lt /tmp/lp2/var/log/ui/')
print('=== DISK /var/log listing ===')
print(sh_out)
print('--- /var/log/chromeos_startup.log ---')
print(sh_raw('tail -n 40 /tmp/lp2/var/log/chromeos_startup.log 2>&1'))
print('--- /var/log/ui logs ---')
print(sh_raw('for f in /tmp/lp2/var/log/ui/sm-boot.log /tmp/lp2/var/log/ui/ui.LATEST; do echo "FILE $f"; tail -n 25 "$f" 2>/dev/null; done'))
