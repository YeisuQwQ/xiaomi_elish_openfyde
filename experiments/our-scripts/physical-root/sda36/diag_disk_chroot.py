import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== processes ==="
ps -eo pid,args | grep -E "start-disk-stack|chroot /newroot|/sbin/session_manager" | grep -v grep
echo "=== find tmp logs of chroot (unshare had private /run, so /tmp is shared!) ==="
ls -la /tmp/*.log 2>/dev/null
echo "=== cryptohomed.log ==="
tail -n 15 /tmp/cryptohomed.log 2>/dev/null
echo "=== powerd.log ==="
tail -n 10 /tmp/powerd.log 2>/dev/null
echo "=== cs.log in physical run (may be hidden by private tmpfs, check /newroot/usr/local/stateful.ext4 size) ==="
ls -lh /newroot/usr/local/stateful.ext4 /newroot/usr/local/disk-launch.log 2>/dev/null
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
