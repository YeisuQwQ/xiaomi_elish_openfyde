import subprocess

adb = r'platform-tools\adb.exe'

def sh(cmd):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'shell', cmd], capture_output=True, text=True, timeout=20)
    return r.stdout + r.stderr

print('=== PMSG RAMOOPS CONTENT ===')
print(sh('cat /sys/fs/pstore/pmsg-ramoops-0'))

print('=== MOUNT LINUX PARTITION READ-ONLY ===')
print(sh('mkdir -p /tmp/linux_p; mount -o ro /dev/block/sda36 /tmp/linux_p && echo MOUNT_OK || echo MOUNT_FAIL'))
print(sh('ls /tmp/linux_p; ls -la /tmp/linux_p/var/log/ui/ 2>&1 | tail -n 10'))
print('=== last boot logs in var/log ===')
print(sh('ls -lt /tmp/linux_p/var/log/ 2>&1 | head -n 20'))
print(sh('cat /tmp/linux_p/var/log/chromeos_startup.log 2>&1 | tail -n 30'))
