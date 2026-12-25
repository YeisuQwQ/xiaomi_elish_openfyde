import subprocess, time
from pathlib import Path

# How to reboot current running 7.3.8 kernel to fastboot without user pressing buttons?
# kernel reboot syscall from serial? No access.
# Check if kernel has USB gadget bound or fastboot accessible: check USB device list on Windows first!
import subprocess as s
r = s.run(['powershell', '-NoProfile', '-Command', "Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\\VID_*' -and $_.Class -ne 'MEDIA' } | Format-Table FriendlyName,Status,InstanceId -AutoSize | Out-String"], capture_output=True, text=True)
print(r.stdout)
print('Fastboot devices:', s.run([r'platform-tools\fastboot.exe', 'devices', '-l'], capture_output=True, text=True).stdout)
print('ADB devices:', s.run([r'platform-tools\adb.exe', 'devices', '-l'], capture_output=True, text=True).stdout)
