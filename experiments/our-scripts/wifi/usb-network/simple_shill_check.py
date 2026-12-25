import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(c_str, t=10):
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ' + c_str, timeout=t)
    return so.read().decode('utf-8', 'replace')

print(run('curl -s --max-time 2 http://127.0.0.1:9229/json || echo "9229 not responding"'))
print(run('grep -iE "shill|wpa_supplicant" /var/log/fydeos.log /var/log/syslog /var/log/messages 2>/dev/null | tail -n 25'))
# Also check wpa_supplicant log output via wpa_cli with correct socket dir /run/wpa_supplicant
print(run('ls -la /run/wpa_supplicant/; wpa_cli -p /run/wpa_supplicant -i wlan0 status 2>&1 | head -n 6'))
c.close()
