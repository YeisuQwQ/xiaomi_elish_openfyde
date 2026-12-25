import paramiko

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /etc/init/ui.conf', timeout=10)
orig = so.read().decode('utf-8', 'replace')

# Build clean job from orig: replace start on / stop on with manual start, remove post-start/post-stop that reference cgroups/post-stop scripts
lines = orig.splitlines()
out = []
skip_script = False
for l in lines:
    if l.startswith('start on'):
        out.append('start on manual-start-clean-desktop')
        continue
    if l.startswith('stop on'):
        continue
    if l.strip() in ('post-start script', 'post-stop script', 'post-start exec /usr/share/cros/init/ui-post-stop'):
        skip_script = True
        continue
    if skip_script:
        if l.strip() == 'end script':
            skip_script = False
        continue
    if '"${CHROME_COMMAND_FLAG}"' in l:
        continue
    out.append(l)

clean = '\n'.join(out) + '\n'
print('=== CLEAN JOB CONTENT ===\n', clean[-700:])
sftp = c.open_sftp()
with sftp.file('/etc/init/clean-desktop.conf', 'w') as f:
    f.write(clean)
sftp.close()

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
initctl stop ui 2>/dev/null || true
pkill -9 session_manager 2>/dev/null || true
pkill -9 chrome 2>/dev/null || true
sleep 1
pgrep dbus-daemon >/dev/null || (rm -f /run/dbus.pid; dbus-daemon --system --fork)
pgrep -x mojo_service_manager >/dev/null || (setsid /usr/bin/mojo_service_manager >/tmp/mojo.log 2>&1 </dev/null &)
initctl start powerd 2>/dev/null || true
initctl start cryptohomed 2>/dev/null || true
sleep 2
pkill -9 frecon 2>/dev/null || true
initctl reload-configuration 2>/dev/null || true
initctl start clean-desktop 2>&1
sleep 12
initctl status clean-desktop
ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 8
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null || true
cat /sys/kernel/debug/dri/0/state | grep -E "allocated by|fb=" | head -n 6
curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 4
'''
_, so, se = c.exec_command(cmd, timeout=45)
print('RESULT:\n', so.read().decode('utf-8', 'replace'))
print('ERR:', se.read().decode('utf-8', 'replace')[:200])
c.close()
