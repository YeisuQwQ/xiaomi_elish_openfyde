import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
MAIN=$(ps -eo pid,args | grep "/opt/google/chrome/chrome" | grep -v "type=" | grep -v grep | awk '{print $1}' | head -n 1)
echo "Main chrome pid: $MAIN"
tr '\0' ' ' < /proc/$MAIN/cmdline | tr ' ' '\n' | grep -E "oobe|test|debug|remote|use-angle|use-gl" | head -n 20
cat /etc/chrome_dev.conf
'''
_, so, _ = c.exec_command(cmd, timeout=10)
print(so.read().decode('utf-8', 'replace'))
c.close()
