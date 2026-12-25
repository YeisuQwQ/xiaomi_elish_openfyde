import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl list | grep -E "^(ui|dbus|powerd|cryptohomed|mojo|shill|wpasupplicant|elish)"
echo "=== mnt_chrome mount status ==="
mount | grep mnt_chrome || echo "mnt_chrome NOT mounted"
ls -la /run/namespaces/
echo "=== session_manager args ==="
ps -eo pid,args | grep session_manager | grep -v grep
echo "=== dri owner ==="
cat /sys/kernel/debug/dri/0/state 2>/dev/null | grep "allocated by" | head -n 2
echo "=== touch bridge ==="
ps -eo pid,args | grep ts-bridge | grep -v grep
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
