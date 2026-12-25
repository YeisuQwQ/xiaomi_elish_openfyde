import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=5, banner_timeout=5, auth_timeout=5, look_for_keys=False, allow_agent=False)
# Use pure bash builtin (no fork/exec) to read files instantly
cmd = 'while read -r line; do echo "$line"; done < /sys/bus/platform/devices/1d84000.ufshc/power/runtime_status; echo hi'
_, so, _ = c.exec_command(cmd, timeout=5)
print('builtin output:', so.read().decode())
c.close()
