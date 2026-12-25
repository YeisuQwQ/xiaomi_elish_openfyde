import subprocess, time
from pathlib import Path

fb = r'platform-tools\fastboot.exe'
adb = r'platform-tools\adb.exe'

# Current 7.3.8 kernel is running (no USB). Reboot to fastboot via physical? Check if kernel supports sysrq via serial? No serial.
# Reboot to fastboot using fastboot command if present, else we must ask user OR find USB.
# Wait: check fastboot devices first (if kernel rebooted or fell back):
ofb = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
print('Fastboot devices now:', ofb.strip(), flush=True)
