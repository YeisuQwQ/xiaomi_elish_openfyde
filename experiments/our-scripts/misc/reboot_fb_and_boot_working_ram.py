import subprocess, time, os
from pathlib import Path

# 1. Check if tablet reboots on power cycle? It is in RAM loop downloader state or kernel already finished download and idling in kernel?
# Kernel still has working USB RNDIS (USB vid 1209 enumerated, LinkSpeed 426 Mbps)! It just has no sshd because rootfs mounted after download?
# Check if it returned to fastboot or is still running kernel:
fb = r'platform-tools\fastboot.exe'
o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Fastboot check:', o.strip(), flush=True)

# If not in fastboot, force auto-reboot to Fastboot via an Auto-35s kernel? Even simpler: hardware reboot via fastboot cannot talk to running kernel.
# Use kernel reboot syscall via USB serial? Check if USB serial /dev/ttyUSB exists on Windows (COM port):
ps = "Get-PnpDevice -PresentOnly | Where-Object { $_.Class -eq 'Ports' -or $_.FriendlyName -like '*COM*' } | Select-Object FriendlyName"
print(subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True).stdout, flush=True)
