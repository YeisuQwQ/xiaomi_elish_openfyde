import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

remote_py = r'''import subprocess, os, time, struct

# Check if /dev/sda is readable right now or stuck
st = open('/sys/bus/platform/devices/1d84000.ufshc/power/runtime_status').read().strip()
print('current UFS runtime status:', st, flush=True)

# Try writing a test to power/control first (non-blocking sysfs write)
try:
    with open('/sys/bus/platform/devices/1d84000.ufshc/power/control', 'w') as f:
        f.write('on')
    print('set power/control=on OK', flush=True)
except Exception as e:
    print('power/control err:', e, flush=True)
'''

with c.open_sftp() as sftp:
    with sftp.file('/tmp/ck_ufs.py', 'w') as f:
        f.write(remote_py)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 5 python3 -u /tmp/ck_ufs.py', timeout=12)
print(so.read().decode('utf-8', 'replace'))
c.close()
