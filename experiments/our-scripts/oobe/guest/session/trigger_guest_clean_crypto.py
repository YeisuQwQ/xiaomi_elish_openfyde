import json
import sys
import time
import urllib.request
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19298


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

# Navigate to error-message -> guest link -> GuestTosScreen.nextButton.click()
ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); } catch(e){}')
time.sleep(4)
print('After next:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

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
print('Before accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

print('Accept trigger:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "ok"; } catch(e) { String(e); }'), flush=True)

for i in range(12):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; cat /tmp/mounter_direct_err.log 2>/dev/null | tail -n 4; mount | grep -E "chronos|cryptohome" | head -n 5; grep -iE "PrepareGuestVault|Login failure|SessionStarted|logged in|StartSession" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 3', timeout=12)
    st = so.read().decode('utf-8', 'replace').strip()
    c.close()
    print('   state:\n', st or '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('SUCCESS: ENTERED GUEST DESKTOP!', flush=True)
        break
