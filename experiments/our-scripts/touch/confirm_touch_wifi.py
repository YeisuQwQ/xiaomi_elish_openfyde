import paramiko
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ps -eo pid,comm,args | grep -E "mojo_service|session_manager|chrome|elish-ts-bridge" | grep -v grep | head -n 8
for p in /proc/[0-9]*; do
  if [ "$(cat $p/comm 2>/dev/null)" = "chrome" ]; then
    hits=$(ls -l $p/fd 2>/dev/null | grep event5)
    if [ -n "$hits" ]; then echo "Chrome ${p#/proc/} opened event5: $hits"; fi
  fi
done
curl -s --max-time 3 http://127.0.0.1:9229/json | grep '"url"' | head -n 4
'''
_, so, _ = c.exec_command(cmd, timeout=15)
print(so.read().decode('utf-8', 'replace'))
c.close()

# Now advance to network-selection via CDP
subprocess_ok = True
import subprocess
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19296'], creationflags=0x08000000)
time.sleep(4)

PORT = 19296
try:
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
    t = next((z for z in ts if z.get('type') == 'page'), None)
    print('Page url:', t.get('url') if t else None)
    if t:
        ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
        cur = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True}).get('result', {}).get('result', {}).get('value')
        print('Current screen:', cur)
        if cur == 'connect':
            js = r'''(function(){
              function findBtn(root, d) {
                if (d > 20) return null;
                for (const el of root.querySelectorAll('*')) {
                  if (el.shadowRoot) { const r = findBtn(el.shadowRoot, d+1); if (r) return r; }
                  if (el.tagName === 'CR-BUTTON' && (el.innerText || '').trim() === 'Get started') {
                    const r = el.getBoundingClientRect();
                    if (r.width > 40) return el;
                  }
                }
                return null;
              }
              const b = findBtn(document, 0);
              if (b) { b.click(); return 'ok'; }
              return 'no';
            })()'''
            print('Advance:', m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': js, 'returnByValue': True}))
            time.sleep(4)
            cur2 = m.cdp_call(ws, 3, 'Runtime.evaluate', {'expression': 'window.OobeAPI.getCurrentScreenName()', 'returnByValue': True}).get('result', {}).get('result', {}).get('value')
            print('Now screen:', cur2)
        ws.close()
except Exception as e:
    print('CDP check err:', e)
