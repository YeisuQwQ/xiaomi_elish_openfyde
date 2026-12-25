import subprocess

adb = r'platform-tools\adb.exe'
cmd = r'''
ls -la /data/misc/ 2>/dev/null | head -n 20
ls -la /cache/ 2>/dev/null | head -n 20
find /data /cache /mnt -name "*pstore*" -o -name "*last_kmsg*" -o -name "*console-ramoops*" -o -name "*kernel*.log" 2>/dev/null | head -n 30
dmesg | grep -i ramoops | head -n 10
ls -la /sys/fs/pstore/
'''
r = subprocess.run([adb, '-s', 'YOUR_SERIAL', 'exec-out', 'sh', '-c', cmd], capture_output=True, timeout=25)
print(r.stdout.decode('utf-8', 'replace'))
