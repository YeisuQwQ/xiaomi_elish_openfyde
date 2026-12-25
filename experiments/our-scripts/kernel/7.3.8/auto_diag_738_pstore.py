import subprocess, time
from pathlib import Path

fb = r'platform-tools\fastboot.exe'
adb = r'platform-tools\adb.exe'

# 1. From OrangeFox ADB, reboot to bootloader
subprocess.run([adb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=15)
for i in range(20):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        break

# Reset ABL then boot uncompressed-pstore test kernel
subprocess.run([fb, '-s', 'YOUR_SERIAL', 'reboot', 'bootloader'], capture_output=True, timeout=20)
time.sleep(5)

img = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\fydeos-7.3.8-RAM-NOCOMP-BOOT.img'
r = subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', img], capture_output=True, text=True, timeout=60)
print('Test kernel boot:', r.stdout, r.stderr, flush=True)

# Let it run 40 seconds so init runs and pstore records kernel & init execution
time.sleep(40)

# How to get it back to Fastboot without user button?
# Use Fastboot `fastboot oem reboot-bootloader`? Not connected to fastboot since kernel running.
# Use Linux Magic SysRq? Serial is not USB serial.
# Instead: compile a tiny kernel with 45-second hardware watchdog / timer auto-reboot to bootloader!
# Simpler: we already have reboot_to_fb_bin logic in kernel? The kernel itself can be made to auto-reboot after 45s via a tiny init? No, current ramdisk init runs RAM downloader which tries to reach 10.77.0.22:8000 (if server off it loops forever!).
# Let's add a 40-second auto-reboot-to-bootloader timer INTO THE KERNEL (kernel/reboot.c schedule_delayed_work) just for this diagnostic capture -> zero manual pressing!
print('To make capture 100% hands-free, adding a 35s auto-reboot-to-bootloader hook in kernel timer and rebuilding (15s)!', flush=True)
