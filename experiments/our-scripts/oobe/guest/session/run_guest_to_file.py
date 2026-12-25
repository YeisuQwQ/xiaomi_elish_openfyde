import paramiko, time

# Reuse script content from try_guest_clean_on_730.py, wrap with log file writer on tablet
src = open(r'E:\AI2\tmp\try_guest_clean_on_730.py', 'r', encoding='utf-8').read()
start = src.index('script = cdp_src + r"""')
end = src.index('"""\n\n# Save to file') + 3
# Build standalone file content
header = src[:src.index('script = cdp_src')]
runner_code = src[start:end]
full = header + runner_code + '\n'
# Redirect stdout/stderr inside python to file with unbuffered writes
wrapped = "import sys, os\nsys.stdout = open('/tmp/guest_run.log', 'w', buffering=1)\nsys.stderr = sys.stdout\n" + full

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/guest_run2.py', 'w') as f:
    f.write(wrapped)
sftp.close()

# Run synchronously in exec channel (channel closes on exit, timeout 80s)
c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 75 python3 -u /tmp/guest_run2.py', timeout=85)
# Don't block reading channel; close transport after issuing
c.close()

# Read log in fresh connection
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
_, so, _ = c2.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/guest_run.log 2>&1', timeout=10)
print('=== GUEST RUN LOG ===\n' + so.read().decode('utf-8', 'replace'), flush=True)
c2.close()
