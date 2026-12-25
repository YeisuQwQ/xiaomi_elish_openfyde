import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== ui status and chrome pids ==="
initctl status ui
ps -eo pid,args | grep "chrome" | grep -v "type=" | grep -v grep | head -n 3

echo "=== guest / vault / login failures in ui logs ==="
for f in $(ls -t /var/log/ui/ui.* | head -n 3); do
  echo "--- $f ---"
  grep -iE "guest|vault|cryptohome|mount_performer|login_performer|SessionStarted|StartSession|error_id|Failed" "$f" 2>/dev/null | grep -vE "Method call|interface:|signature:|member:|Attestation|Carrier|Rmad|Bluetooth|Tpm" | tail -n 25
done

echo "=== cryptohomed status & process ==="
initctl status cryptohomed
ps -eo pid,args | grep -i cryptohome | grep -v grep
ls -la /run/cryptohome /run/namespaces /run/namespaces/mnt_chrome /home/chronos 2>&1 | head -n 25
mount | grep -iE "cryptohome|chronos|loop" | tail -n 10

echo "=== cryptohome namespace mounter error log if exists ==="
ls -la /tmp/*mounter* /tmp/nsm* 2>/dev/null
'''
_, so, se = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:300])
c.close()
