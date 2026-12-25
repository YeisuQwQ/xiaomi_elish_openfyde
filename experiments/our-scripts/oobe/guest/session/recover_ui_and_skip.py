import subprocess as s
from pathlib import Path

# Extract clean ui.conf from local rootfs.ext4 via WSL
code = r'''
import subprocess as s
from pathlib import Path
root_img = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
s.run(['bash', '-c', 'mkdir -p /tmp/ro-ui && mount -o ro,loop ' + root_img + ' /tmp/ro-ui >/dev/null 2>&1'], check=True)
orig_ui = Path('/tmp/ro-ui/etc/init/ui.conf').read_text()
s.run(['bash', '-c', 'umount -l /tmp/ro-ui >/dev/null 2>&1 || true'], check=False)
fixed_ui = orig_ui.replace('/sbin/session_manager \\', '/sbin/session_manager --oobe-skip-to-login \\')
Path('/mnt/e/AI2/tmp/ui_clean_skip.conf').write_text(fixed_ui)
'''
Path(r'E:\AI2\tmp\extract_ui.py').write_text(code)
s.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'python3', '/mnt/e/AI2/tmp/extract_ui.py'], check=True)

fixed_ui = Path(r'E:\AI2\tmp\ui_clean_skip.conf').read_text(encoding='utf-8')
ssh_base = ['ssh', '-i', r'E:\AI2\tmp\elish-key\id_ed25519', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', '-o', 'ConnectTimeout=6', 'root@10.77.0.1']

s.run(ssh_base + ['export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat > /etc/init/ui.conf'], input=fixed_ui.encode(), check=True, timeout=15)
print('ui.conf restored cleanly with --oobe-skip-to-login')

cmd = (
    'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; '
    'rm -f /etc/init/ui.override; '
    'initctl reload-configuration; '
    'pkill -9 ts_typea 2>/dev/null || true; sleep 1; '
    'chmod 666 /dev/uinput; (setsid /tmp/ts_typea >/tmp/ts_typea.log 2>&1 &); sleep 2; '
    'NEW_EV=""; for e in /dev/input/event*; do nm=$(cat /sys/class/input/$(basename $e)/device/name 2>/dev/null); if [ "$nm" = "ElisTouchScreen" ]; then NEW_EV=$e; fi; done; '
    'echo "New ev: $NEW_EV"; '
    'echo "SUBSYSTEM==\\"input\\", KERNEL==\\"$(basename $NEW_EV)\\", ENV{ID_INPUT_TOUCHSCREEN}=\\"1\\", ENV{ID_INPUT_TABLET}=\\"1\\"" > /etc/udev/rules.d/98-elis-typea.rules; '
    'udevadm control --reload-rules 2>/dev/null || true; udevadm trigger --action=change /sys/class/input/$(basename $NEW_EV) 2>/dev/null || true; sleep 1; '
    'initctl stop ui 2>/dev/null || true; sleep 1; pkill -9 chrome 2>/dev/null || true; pkill -9 session_manager 2>/dev/null || true; sleep 1; '
    'rm -f /var/log/ui/ui.LATEST; '
    'initctl start ui; sleep 10; '
    'echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; initctl stop powerd 2>/dev/null || true; '
    'ps -eo pid,stat,comm | grep -E "chrome|session_" | head -n 8; '
    'curl -s --max-time 4 http://127.0.0.1:9229/json | grep -E "title|url" | head -n 8'
)
r = s.run(ssh_base + [cmd], capture_output=True, timeout=45)
print(r.stdout.decode('utf-8', 'replace'))
print(r.stderr.decode('utf-8', 'replace')[:300])
