import subprocess, time

# Current kernel has no reboot guard (it is our 7.3.8 kernel compiled fresh), can we trigger reboot via sysrq or reboot syscall?
# We don't have shell access to it yet, so reboot to bootloader via physical power? No - Fastboot boot can't interrupt running kernel.
# Instead we CANNOT interrupt running kernel without physical power button OR sysrq via serial!
# Check if any USB gadget from kernel (sercon / ttyGS) is up? Check fastboot/adb:
fb = r'platform-tools\fastboot.exe'
adb = r'platform-tools\adb.exe'
print('fastboot devices:', subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout, flush=True)
print('adb devices:', subprocess.run([adb, 'devices', '-l'], capture_output=True, text=True).stdout, flush=True)
