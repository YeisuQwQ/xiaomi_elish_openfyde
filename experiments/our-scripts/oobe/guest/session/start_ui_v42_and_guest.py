import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Remove pre-start line from ui.conf so ui starts cleanly (all pre-conditions are already set up and running!)
grep -v '^pre-start ' /etc/init/ui.conf > /tmp/ui_nops.conf && cp /tmp/ui_nops.conf /etc/init/ui.conf
# Also ensure mojo socket exists (elish-pre-desktop had pgrep pattern bug earlier; start mojo if not running)
if ! ls /run/mojo/service_manager.sock >/dev/null 2>&1; then
  setsid /usr/bin/mojo_service_manager >/tmp/mojo_v42.log 2>&1 </dev/null &
  sleep 2
fi
ls -la /run/mojo/

# Ensure touch bridge running (single instance)
if ! pgrep -x elish-ts-bridge >/dev/null; then
  setsid /usr/sbin/elish-ts-bridge >/tmp/ts_v42.log 2>&1 </dev/null &
  sleep 2
fi
udevadm control --reload-rules 2>/dev/null || true

# Ensure /run/namespaces/mnt_chrome is plain file (NOT mounted) so session_manager creates its own namespace in shared ns visible to cryptohomed!
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
rm -f /run/namespaces/mnt_chrome
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl reload-configuration 2>/dev/null || true
initctl start ui 2>&1 || true
sleep 15
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
initctl status ui
ps -eo pid,args | grep session_manager | grep -v grep
mount | grep mnt_chrome
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 3
'''
_, so, _ = c.exec_command(cmd, timeout=35)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()
