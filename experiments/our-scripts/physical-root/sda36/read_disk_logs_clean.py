import subprocess

adb = r'platform-tools\adb.exe'
def sh(cmd):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'sh', '-c', cmd], capture_output=True, timeout=30)
    return r.stdout.decode('utf-8', 'replace')

print(sh('ls -la /tmp/lp3/var/log/ /tmp/lp3/var/log/ui/ /tmp/lp3/var/log/chrome/'))
for f in ['chromeos_startup.log', 'elish-disk-boot.log']:
    print(f'=== {f} ===')
    print(sh(f'tail -n 40 /tmp/lp3/var/log/{f} 2>&1'))
for f in ['sm-boot.log', 'ui.LATEST']:
    print(f'=== ui/{f} ===')
    print(sh(f'tail -n 40 /tmp/lp3/var/log/ui/{f} 2>&1'))

# Check pmsg-ramoops-0 via binary clean pull to search for 7.3.8 logs or last messages before reboot
subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'cat /sys/fs/pstore/pmsg-ramoops-0'], capture_output=True)
p = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'cat /sys/fs/pstore/pmsg-ramoops-0'], capture_output=True, timeout=30)
open(r'E:\AI2\tmp\pmsg-738.bin', 'wb').write(p.stdout)
print('pmsg bytes:', len(p.stdout))
