import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
export LSB_RELEASE="16700.56.23.11"
mkdir -p /run/mojo
chmod 777 /run/mojo

# Kill chrome/session_manager via killall (no initctl)
killall -9 chrome session_manager 2>/dev/null || true
sleep 1

# Start mojo_service_manager cleanly
nohup /usr/bin/mojo_service_manager >/tmp/mojo_ok.log 2>&1 </dev/null &
sleep 3
ls -la /run/mojo/

# Ensure physical sda36 mounted and user data bound
mkdir -p /mnt/phys
mount /dev/sda36 /mnt/phys 2>/dev/null || true
mkdir -p /mnt/phys/home/.shadow /mnt/phys/home/chronos /mnt/phys/home/user /mnt/phys/home/root
mount --bind /mnt/phys/home/.shadow /home/.shadow 2>/dev/null || true
mount --bind /mnt/phys/home/chronos /home/chronos 2>/dev/null || true
mount --bind /mnt/phys/home/user /home/user 2>/dev/null || true
mount --bind /mnt/phys/home/root /home/root 2>/dev/null || true

# Ensure mnt_chrome plain file
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
touch /run/namespaces/mnt_chrome; chmod 666 /run/namespaces/mnt_chrome

# Ensure powerd running (for session_manager)
pgrep -x powerd >/dev/null || (nohup /usr/bin/powerd >/tmp/pd_run.log 2>&1 </dev/null &)

pkill -9 frecon 2>/dev/null || true
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness

# Start session_manager via Upstart? Use direct minijail0 setsid (works immediately)
setsid minijail0 -i --no-default-runtime-environment -u session_manager -g session_manager -c "all=ep" -B 3 -- /sbin/session_manager >/var/log/ui/sm_ok.log 2>&1 </dev/null &
echo OK_LAUNCHED
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode(), flush=True)
time.sleep(14)

_, so2, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2; ps -eo comm | grep -c chrome; curl -s --max-time 3 http://127.0.0.1:9229/json | grep \'"url"\' | head -n 3', timeout=15)
print('CHECK:\n' + so2.read().decode('utf-8', 'replace'), flush=True)
c.close()
