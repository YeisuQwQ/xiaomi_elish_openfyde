import json
import sys
import time
import urllib.request
import subprocess
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19312'], creationflags=0x08000000)
time.sleep(3)
PORT = 19312


def ev(js):
    for _ in range(6):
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
print('Initial screen:', cur, flush=True)

# Step 1: go to network-selection -> next -> error-message -> guest link -> guest-tos
if cur == 'connect':
    ev('''(function(){
      function fb(r, d) { if(d>20) return null; for(const e of r.querySelectorAll('*')){ if(e.shadowRoot){const x=fb(e.shadowRoot,d+1); if(x) return x;} if(e.tagName==='CR-BUTTON' && (e.innerText||'').trim()==='Get started'){const rc=e.getBoundingClientRect(); if(rc.width>40) return e;}} return null; }
      const b = fb(document, 0); if (b) b.click();
    })()''')
    time.sleep(5)
print('After Get started:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

if ev('window.OobeAPI.getCurrentScreenName()') == 'network-selection':
    # If WiFi connected Next is enabled, else advance via error route: try nextButton.click() first
    ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); } catch(e){}')
    time.sleep(5)
print('After Network next:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Ensure on error-message so error-guest-signin-link is visible and bound
if ev('window.OobeAPI.getCurrentScreenName()') != 'error-message':
    # Navigate via advanceToScreen('error-message') after setting network offline? Better: click error screen if available
    ev('try { window.OobeAPI.advanceToScreen("error-message"); } catch(e){}')
    time.sleep(4)

print('Before guest link screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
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
  if (l) { l.click(); return 'clicked'; }
  return 'nolink';
})()''')
time.sleep(4)
print('Before accept screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

print('Trigger accept:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "ok"; } catch(e) { String(e); }'), flush=True)

for i in range(12):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; grep -E "cryptohomed:" /tmp/cryptohomed_stderr.log 2>/dev/null | tail -n 2; grep -iE "PrepareGuestVault|SessionStarted|StartSession|logged in|UserLoggedIn" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 3; ps -eo args | grep "chrome" | grep -v "type=" | grep -v grep | head -n 1 | grep -o "login-user=[^ ]*" || true', timeout=12)
    st = so.read().decode('utf-8', 'replace').strip()
    c.close()
    print('   latest state:\n', st[-400:] if st else '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('🎉 SUCCESS: ENTERED GUEST DESKTOP SESSION!', flush=True)
        break
