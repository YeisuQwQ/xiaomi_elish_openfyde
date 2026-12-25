import subprocess, time, paramiko

subprocess.run(['powershell', '-NoProfile', '-Command', '''
$p = Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\\VID_1209*' }
if ($p) { Disable-PnpDevice -InstanceId $p.InstanceId -Confirm:$false -ErrorAction SilentlyContinue; Start-Sleep -Seconds 3; Enable-PnpDevice -InstanceId $p.InstanceId -Confirm:$false -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 6
Get-NetAdapter -IncludeHidden | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' } | ForEach-Object {
  Remove-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -Confirm:$false -ErrorAction SilentlyContinue
  New-NetIPAddress -InterfaceIndex $_.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
}
'''], capture_output=True, timeout=30)

for i in range(6):
    time.sleep(3)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=4, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 40 /var/log/elish-clean-guest.log 2>&1; ps -eo pid,args | grep -E "session_manager|chrome|cryptohomed" | grep -v grep | head -n 8; mount | grep -E "mnt_chrome|stateful" | head -n 5; cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 1', timeout=10)
        print('SSH OK:\n' + so.read().decode('utf-8', 'replace'), flush=True)
        c.close()
        break
    except Exception as e:
        print(f'iter {i} {type(e).__name__}', flush=True)
