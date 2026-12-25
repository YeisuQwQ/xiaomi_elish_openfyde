import subprocess as s
from pathlib import Path

code = r'''
from pathlib import Path
import subprocess as s
root_img = '/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44/rootfs.ext4'
s.run(['bash', '-c', 'mkdir -p /tmp/ro-ui2 && mount -o ro,loop ' + root_img + ' /tmp/ro-ui2 >/dev/null 2>&1'], check=True)
orig_ui = Path('/tmp/ro-ui2/etc/init/ui.conf').read_text()
s.run(['bash', '-c', 'umount -l /tmp/ro-ui2 >/dev/null 2>&1 || true'], check=False)
Path('/mnt/e/AI2/tmp/ui_orig_clean.conf').write_text(orig_ui)
'''
Path(r'E:\AI2\tmp\ex_ui2.py').write_text(code)
s.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'python3', '/mnt/e/AI2/tmp/ex_ui2.py'], check=True)

orig_ui = Path(r'E:\AI2\tmp\ui_orig_clean.conf').read_text(encoding='utf-8')
assert '--oobe-skip-to-login' not in orig_ui, 'original ui.conf in rootfs already contains skip flag! Will strip it'
orig_ui = orig_ui.replace(' --oobe-skip-to-login', '')

ssh = ['ssh', '-i', r'E:\AI2\tmp\elish-key\id_ed25519', '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL', 'root@10.77.0.1']
s.run(ssh + ['export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat > /etc/init/ui.conf'], input=orig_ui.encode(), check=True, timeout=15)
print('Pushed clean original ui.conf')

cmd = (
    'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; '
    'initctl stop ui 2>/dev/null || true; sleep 1; '
    'pkill -9 session_manager 2>/dev/null || true; pkill -9 chrome 2>/dev/null || true; sleep 1; '
    'initctl reload-configuration; rm -f /var/log/ui/ui.LATEST; '
    'initctl start ui; sleep 10; '
    'echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; initctl stop powerd 2>/dev/null || true; '
    'initctl status ui; ps -eo pid,stat,comm | grep -c chrome; '
    'curl -s --max-time 4 http://127.0.0.1:9229/json | grep "\"url\"" | head -n 4'
)
r = s.run(ssh + [cmd], capture_output=True, text=True, timeout=40)
print(r.stdout)
