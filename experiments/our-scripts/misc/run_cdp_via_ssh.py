import paramiko

code = open(r'E:\AI2\tmp\run_cdp_on_tablet.py', 'r', encoding='utf-8').read()

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/run_cdp_guest.py', 'w') as f:
    f.write(code)
sftp.close()

# Run in foreground (no background sleep issues) with timeout 70s
cmd = 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 70 python3 /tmp/run_cdp_guest.py > /tmp/cdp_guest_run.log 2>&1; cat /tmp/cdp_guest_run.log; echo "=== NSM INTERCEPT LOG ==="; grep -E "INTERCEPT|MOUNTER" /var/log/ui/ui.LATEST /var/log/*.log /tmp/*.log 2>/dev/null | head -n 20'
_, so, _ = c.exec_command(cmd, timeout=80)
print(so.read().decode('utf-8', 'replace'))
c.close()
