import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /newroot/var/log/ui/ 2>&1
echo "=== sm-disk.log ==="
cat /newroot/var/log/ui/sm-disk.log 2>/dev/null | tail -n 20
echo "=== ui.* ==="
for f in /newroot/var/log/ui/ui.*; do
  if [ -f "$f" ] && [ $(stat -c%s "$f") -gt 100 ]; then
    tail -n 15 "$f"
    break
  fi
done
'''
_, so, _ = c.exec_command(cmd, timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
