import subprocess

adb = r'platform-tools\adb.exe'
def sh(cmd):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'shell', cmd], capture_output=True, text=True, timeout=20)
    return r.stdout + r.stderr

print('=== PSTORE FILES ===')
print(sh('ls -la /sys/fs/pstore/'))
print('=== PMSG CONTENT ===')
print(sh('cat /sys/fs/pstore/pmsg-ramoops-0 2>/dev/null'))

print('=== CONSOLE RAMOOPS IF ANY ===')
print(sh('cat /sys/fs/pstore/console-ramoops* 2>/dev/null | tail -n 150'))

print('=== MOUNT PHYSICAL LINUX RW AND READ BOOT LOGS ===')
print(sh('mkdir -p /tmp/lp; mount -o rw /dev/block/sda36 /tmp/lp && echo MOUNT_OK || echo MOUNT_FAIL'))
print(sh('ls -lt /tmp/lp/var/log/ 2>&1 | head -n 20'))
print('--- chromeos_startup.log ---')
print(sh('tail -n 30 /tmp/lp/var/log/chromeos_startup.log 2>&1'))
print('--- sm-boot.log ---')
print(sh('tail -n 20 /tmp/lp/var/log/ui/sm-boot.log 2>&1'))
print('--- ui logs ---')
print(sh('ls -lt /tmp/lp/var/log/ui/ 2>&1; for f in /tmp/lp/var/log/ui/ui.*; do [ -s "$f" ] && tail -n 15 "$f"; done 2>&1 | head -n 40'))
