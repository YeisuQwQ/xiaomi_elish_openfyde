import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cat /etc/dbus-1/system.d/*flimflam* /etc/dbus-1/system.d/*wpa* 2>/dev/null | head -n 40

pkill -9 shill 2>/dev/null || true
sleep 1

# Run exact original minijail command in foreground with timeout 5s to capture its stderr
timeout 5 minijail0 -u shill -g shill -G -n -B 20 -c 800003de0 --ambient -i -- /usr/bin/shill --log-level=0 2>&1 | head -n 20
echo "exit after timeout test"
'''
_, so, se = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
print('ERR:', se.read().decode('utf-8', 'replace')[:300])
c.close()
