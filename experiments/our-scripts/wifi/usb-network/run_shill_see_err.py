import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(cmd, t=15):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

# 1. Run wpa_supplicant natively in background and verify it stays up
o, e = run('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -la /etc/ssl/openssl.cnf* /var/lib/shill /run/wpa_supplicant 2>&1; setsid /usr/sbin/wpa_supplicant -u -O/run/wpa_supplicant >/tmp/wpa_o.log 2>&1 </dev/null & sleep 3; ps -eo pid,args | grep wpa_supplicant | grep -v grep; cat /tmp/wpa_o.log | head -n 15')
print('WPA:\n', o, e[:200])

# 2. Run shill directly (without minijail wrapper first to see if minijail is what fails)
o, e = run('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 5 /usr/bin/shill --log-level=0 2>&1 | head -n 25')
print('SHILL DIRECT:\n', o, e[:200])
c.close()
