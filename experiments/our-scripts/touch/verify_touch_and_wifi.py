import json
import sys
import time
import urllib.request
import subprocess

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19294'], creationflags=0x08000000)
time.sleep(4)

PORT = 19294


def run_js(js):
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
    t = next(z for z in ts if z.get('type') == 'page')
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
    ws.close()
    return r.get('result', {}).get('result', {}).get('value')


print('Current screen:', run_js('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

# Check if touch_device_manager matched by reading chrome fds on event5
import paramiko
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -l /proc/$(pgrep -f "chrome.*login-manager" | head -n 1)/fd 2>/dev/null | grep event5; for p in /proc/[0-9]*; do if [ "$(cat $p/comm)" = "chrome" ]; then ls -l $p/fd 2>/dev/null | grep event5 && break; fi; done; mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null; cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2', timeout=10)
print('Touch fd & DRM display owner:\n', so.read().decode('utf-8', 'replace'))
c.close()

# Advance from connect -> network-selection if on connect
st = run_js('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : ""')
if st == 'connect':
    res = run_js(r'''(function(){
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
      if (b) { b.click(); return 'clicked Get started'; }
      return 'no btn';
    })()''')
    print('Advance:', res, flush=True)
    time.sleep(5)
    print('Now screen:', run_js('window.OobeAPI.getCurrentScreenName()'), flush=True)
