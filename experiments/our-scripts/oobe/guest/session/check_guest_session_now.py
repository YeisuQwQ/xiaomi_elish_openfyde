import paramiko, time, json

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

for i in range(12):
    cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 10
echo "=== mounts ==="
mount | grep -E "chronos|/home/|dm-|sda36"
echo "=== procs ==="
ps -eo comm | grep -E "session_manager|chrome|cryptohome" | sort | uniq -c
echo "=== dri ==="
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2
echo "=== oobe/api in log ==="
grep -iE "OobeTestApi|loginAsGuest|PrepareGuestVault|SessionStarted|StartSession|cryptohome" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 6
'''
    _, so, _ = c.exec_command(cmd, timeout=12)
    out = so.read().decode('utf-8', 'replace')
    print(f'=== CHECK {i} ===\n{out}', flush=True)
    if 'chrome://oobe' not in out and '"url": ""' not in out[:200]:
        pass
    time.sleep(4)
c.close()
