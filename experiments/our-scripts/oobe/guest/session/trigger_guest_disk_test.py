import subprocess
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Clean old tunnels and start a fresh one on 19377
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19377'], creationflags=0x08000000)
time.sleep(4)
PORT = 19377

ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))


def ev(expr):
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
    try:
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r.get('result', {}).get('result', {}).get('value', r)
    finally:
        ws.close()


cur = ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href')
print('Current screen:', cur, flush=True)

# Go Get started -> error-message -> guest link -> guest-tos
if cur == 'connect':
    ev('''(function(){
      function fb(r, d) { if(d>20) return null; for(const e of r.querySelectorAll('*')){ if(e.shadowRoot){const x=fb(e.shadowRoot,d+1); if(x) return x;} if(e.tagName==='CR-BUTTON' && (e.innerText||'').trim()==='Get started'){const rc=e.getBoundingClientRect(); if(rc.width>40) return e;}} return null; }
      const b = fb(document, 0); if (b) b.click();
    })()''')
    time.sleep(4)
print('Screen after start:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Advance to error-message so guest link is available, or advanceToScreen
if ev('window.OobeAPI.getCurrentScreenName()') != 'error-message':
    ev('try { window.OobeAPI.advanceToScreen("error-message"); } catch(e) {}')
    time.sleep(4)
print('Screen for guest link:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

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
  if (l) l.click();
})()''')
time.sleep(4)
print('Screen before accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

print('Click accept:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked" } catch(e) { String(e) }'), flush=True)

import paramiko
for i in range(15):
    time.sleep(4)
    # Check via fresh ssh exec status
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=5, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|sda36" | head -n 6; grep -iE "PrepareGuestVault|SessionStarted|UserLoggedIn|error_id|cryptohome" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 4', timeout=8)
        st = so.read().decode('utf-8', 'replace').strip()
        c.close()
        print(f'[{i}] mounts & logs:\n{st[-600:]}', flush=True)
    except Exception as e:
        print(f'[{i}] ssh err {type(e).__name__}', flush=True)

    try:
        u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
        print(f'    page: {u}', flush=True)
        if 'chrome://oobe' not in str(u):
            print('SUCCESS ENTERED GUEST DESKTOP!', flush=True)
            break
    except Exception as e:
        print(f'    ev err: {type(e).__name__} (may be transitioning to session)', flush=True)
