import subprocess as s
import time

ssh = ['ssh', '-i', r'E:\AI2\tmp\elish-key\id_ed25519', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', '-o', 'ConnectTimeout=6', 'root@10.77.0.1']

cmd = (
    'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; '
    'initctl stop ui 2>/dev/null || true; sleep 1; '
    'pkill -9 chrome 2>/dev/null || true; pkill -9 session_manager 2>/dev/null || true; sleep 1; '
    'rm -f /var/log/ui/ui.LATEST; '
    'initctl start ui; sleep 12; '
    'echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; initctl stop powerd 2>/dev/null || true; '
    'initctl status ui; curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E "title|url" | head -n 6'
)
r = s.run(ssh + [cmd], capture_output=True, text=True, timeout=40)
print(r.stdout)
