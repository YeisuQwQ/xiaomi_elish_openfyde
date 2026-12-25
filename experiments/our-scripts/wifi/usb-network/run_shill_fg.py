import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
/usr/bin/shill --log-level=0 >/tmp/shill_fg.log 2>&1 &
SPID=$!
sleep 5
echo "shill running? "
ps -p $SPID -o pid,args
cat /tmp/shill_fg.log | head -n 25
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
