import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Check where /mnt/stateful_partition and /home/.shadow and /home/chronos are mounted and their free space
cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
df -h /mnt/stateful_partition /home/.shadow /tmp /var
echo "=== usage of stateful ==="
du -sh /mnt/stateful_partition/* /mnt/stateful_partition/unencrypted/* 2>/dev/null | sort -h | tail -n 15
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
