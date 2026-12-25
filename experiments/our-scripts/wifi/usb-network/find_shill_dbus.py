import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(cmd):
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ' + cmd, timeout=15)
    return so.read().decode('utf-8', 'replace')

print('=== shill PID & uptime ===')
print(run('ps -eo pid,etime,args | grep -E "shill|wpa_supplicant" | grep -v grep'))
print('=== shill log files (rsyslog) ===')
print(run('ls -la /var/log/ | head -n 25'))
print(run('grep -iE "shill" /var/log/messages 2>/dev/null | tail -n 30'))
# Find Manager object path from shill strings:
print('=== manager object path in shill binary ===')
print(run("grep -a -o -E '/org/[a-zA-Z0-9_/]+' /usr/bin/shill | sort -u | head -n 20"))
c.close()
