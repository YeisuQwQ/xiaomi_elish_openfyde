import paramiko
import subprocess
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Compile on tablet? Compile in WSL static first
s = subprocess.run(['wsl.exe', '-d', 'Debian', '--', 'bash', '-c',
    "/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/toolchain/usr/bin/clang --target=aarch64-linux-gnu --sysroot=/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/sysroot -march=armv8.2-a+norcpc -static -O2 -w /mnt/e/AI2/tmp/setup_mnt_ns.c -o /mnt/e/AI2/tmp/setup_mnt_ns_bin"],
    capture_output=True, text=True)
print('compile rc', s.returncode)

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\setup_mnt_ns_bin', '/tmp/setup_mnt_ns')
sftp.chmod('/tmp/setup_mnt_ns', 0o755)
sftp.close()

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
/tmp/setup_mnt_ns &
sleep 2
ls -la /run/namespaces/mnt_chrome
mount | grep mnt_chrome

# Restart cryptohomed cleanly (logging stderr)
cat > /etc/init/cryptohomed.conf <<'EOF'
description "cryptohome"
start on started boot-services
stop on stopping pre-shutdown
respawn
expect fork
exec cryptohomed --noclose --direncryption --fscrypt_v2
EOF
# Simpler: use exec without expect fork so upstart tracks cryptohomed pid properly:
cat > /etc/init/cryptohomed.conf <<'EOF'
description "cryptohome"
start on started boot-services
stop on stopping pre-shutdown
respawn
script
  exec cryptohomed --noclose --direncryption --fscrypt_v2 >> /tmp/cryptohomed_stderr.log 2>&1
end script
EOF
initctl stop cryptohomed 2>/dev/null || true
pkill -9 cryptohomed 2>/dev/null || true
sleep 1
initctl reload-configuration 2>/dev/null || true
initctl start cryptohomed 2>&1
sleep 5
ps -eo pid,args | grep cryptohomed | grep -v grep | head -n 2
'''
_, so, _ = c.exec_command(cmd, timeout=20)
print(so.read().decode('utf-8', 'replace'))
c.close()

# Trigger guest accept via CDP
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19302'], creationflags=0x08000000)
time.sleep(3)
PORT = 19302


def ev(js):
    for _ in range(5):
        try:
            ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=4).read())
            t = next((z for z in ts if z.get('type') == 'page'), None)
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
                ws.close()
                return r.get('result', {}).get('result', {}).get('value')
            except Exception:
                try:
                    ws.close()
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(1)
    return 'ERR'


cur = ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href')
print('Current screen:', cur, flush=True)
if cur != 'guest-tos':
    ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); } catch(e){}')
    time.sleep(4)
    if ev('window.OobeAPI.getCurrentScreenName()') != 'guest-tos':
        ev('''(function(){
          function fl(root, d) {
            if (d > 20) return null;
            for (const el of root.querySelectorAll('*')) {
              if (el.id === 'error-guest-signin-link') return el;
              if (el.shadowRoot) { const r = fl(el.shadowRoot, d+1); if (r) return r; }
            }
            return null;
          }
          const l = fl(document, 0);
          if (l) { l.click(); return 'ok'; }
          return 'no';
        })()''')
        time.sleep(4)

print('Before accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); } catch(e){}')

for i in range(12):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)

    cc = paramiko.SSHClient()
    cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    cc.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 6 /tmp/cryptohomed_stderr.log; mount | grep -E "chronos|cryptohome" | head -n 5', timeout=12)
    st = so.read().decode('utf-8', 'replace').strip()
    cc.close()
    print('   log/mount tail:\n', st or '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('SUCCESS: ENTERED GUEST DESKTOP!', flush=True)
        break
