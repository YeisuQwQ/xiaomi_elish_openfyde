import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

# Launch via /bin/sh -c "nohup ... &" with stdin stdout stderr all redirected to files
_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /usr/bin/nohup /usr/bin/python3 -u /tmp/cdp_run_guest.py >/tmp/cdp_out2.txt 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

time.sleep(25)

c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/cdp_out2.txt 2>&1', timeout=10)
print(so.read().decode('utf-8', 'replace'))
c2.close()
