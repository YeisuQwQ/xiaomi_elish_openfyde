import paramiko
import subprocess
import time

# Check vault mount and login logs via SSH directly
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== nsm errors ==="
cat /tmp/nsm-err.log 2>/dev/null || echo "NO NSM ERRORS"
echo "=== cryptohome mounts ==="
mount | grep -E "cryptohome|home/chronos" | head -n 8
echo "=== ui logs tail for guest/login ==="
grep -iE "Wizard screen|Current screen|Login failure|PrepareGuest|login_screen|LoginScreen|SessionStarted" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 12
curl -s --max-time 3 http://127.0.0.1:9229/json | grep -E '"title"|"url"' | head -n 8
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()
