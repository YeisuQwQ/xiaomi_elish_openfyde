import paramiko

for attempt in range(5):
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 45 /var/log/elish-clean-guest.log 2>&1; echo ===PS; ps -eo pid,args | grep -E "elish-clean-guest|cryptohomed|session_manager|chrome|mojo" | grep -v grep | head -n 15; echo ===DRI; cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2', timeout=12)
        print(so.read().decode('utf-8', 'replace'))
        c.close()
        break
    except Exception as e:
        print(f'attempt {attempt}: {type(e).__name__}', flush=True)
