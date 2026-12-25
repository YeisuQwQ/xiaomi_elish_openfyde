import subprocess

adb = r'platform-tools\adb.exe'
def sh(cmd):
    r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'shell', cmd], capture_output=True, text=True, timeout=20)
    return r.stdout + r.stderr

print(sh('mount -o rw,remount /tmp/linux_p 2>/dev/null || mount -o rw /dev/block/sda36 /tmp/linux_p'))
print(sh('ls -la /tmp/linux_p/sbin/init /tmp/linux_p/usr/lib64/libgbm.so.1.0.0 /tmp/linux_p/usr/lib64/gbm/dri_gbm.so'))
print(sh('ls /tmp/linux_p/lib/modules/'))
print(sh('ls /tmp/linux_p/lib/modules/7.3.8-elish-arm64+ | head -n 10'))
print(sh('cat /tmp/linux_p/etc/init/startup.conf | head -n 25'))
print(sh('cat /tmp/linux_p/etc/init/elish-usbnet.conf | head -n 10'))
print(sh('umount /tmp/linux_p 2>/dev/null; echo cleaned'))
