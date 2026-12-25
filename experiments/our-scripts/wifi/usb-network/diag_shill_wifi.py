import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=20):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== 1. shill wrapper script ==="
cat /usr/share/cros/init/shill.sh
echo "=== 2. shill.conf and wpasupplicant.conf ==="
cat /etc/init/shill.conf
cat /etc/init/wpasupplicant.conf
echo "=== 3. current processes ==="
ps -eo pid,args | grep -iE "shill|wpa_supplicant|dbus-daemon" | grep -v grep
echo "=== 4. find shill logs ==="
find /var/log -iname "*shill*" -o -iname "*net*.log" 2>/dev/null | head -n 10
ls -la /var/log/shill* /var/log/net.log 2>/dev/null
'''
o, e = run(cmd)
print(o)
c.close()
