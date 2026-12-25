import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Launch with nohup via python subprocess.Popen to avoid SSH pipe inheritance
cmd = 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; python3 -c "import subprocess; subprocess.Popen([\'python3\',\'/tmp/cdp_run_guest.py\'], stdout=open(\'/tmp/cdp_res.log\',\'w\'), stderr=subprocess.STDOUT, start_new_session=True)"'
_, so, _ = c.exec_command(cmd, timeout=10)
so.read()
c.close()

time.sleep(20)
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so2, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/cdp_res.log', timeout=10)
print(so2.read().decode('utf-8', 'replace'))
c2.close()
