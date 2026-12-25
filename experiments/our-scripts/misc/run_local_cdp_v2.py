import subprocess, paramiko

subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Kill stale local_cdp.py if still running (its time.sleep(5) after Welcome click or ws blocking read)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 20 python3 -u /tmp/local_cdp.py >/tmp/local_cdp_out.txt 2>&1; cat /tmp/local_cdp_out.txt', timeout=28)
print(so.read().decode('utf-8', 'replace'))
c.close()
