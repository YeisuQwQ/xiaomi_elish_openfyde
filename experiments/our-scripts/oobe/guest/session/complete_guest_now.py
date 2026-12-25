import json
import sys
import time
import urllib.request
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19298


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


def ssh_check(cmd):
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ' + cmd, timeout=12)
    out = so.read().decode('utf-8', 'replace')
    c.close()
    return out


# Click visible error-guest-signin-link via PolymerElementApi or direct click
r1 = ev('''(function(){
  function fl(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = fl(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = fl(document, 0);
  if (l) {
    const r = l.getBoundingClientRect();
    l.click();
    return JSON.stringify({clicked: true, x: r.x+r.width/2, y: r.y+r.height/2});
  }
  return 'not found';
})()''')
print('Link click:', r1, flush=True)
time.sleep(5)
print('Screen after link:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Use OobeAPI.loginAsGuest() which works ON guest-tos screen!
r2 = ev('''(function(){
  const api = window.OobeAPI;
  const s = api.getCurrentScreenName();
  if (s === 'guest-tos') {
    // Also click inner visible button to trigger natural flow
    setTimeout(() => { try { api.loginAsGuest(); } catch(e) {} }, 150);
    return 'scheduled loginAsGuest on guest-tos';
  }
  return 'not on guest-tos, screen=' + s;
})()''')
print('loginAsGuest:', r2, flush=True)

for i in range(10):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)
    st = ssh_check('mount | grep -E "cryptohome|home/chronos" | head -n 4; grep -E "INTERCEPT|MOUNTER_ARG" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 3')
    print('   mount/intercept:\n', st.strip() or '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('SUCCESSFULLY ENTERED GUEST DESKTOP!', flush=True)
        break
