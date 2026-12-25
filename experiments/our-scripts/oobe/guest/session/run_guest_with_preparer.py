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


# Navigate to guest flow cleanly
ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); } catch(e){}')
time.sleep(4)
print('After next:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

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
      if (l) { l.click(); return 'clicked'; }
      return 'nolink';
    })()''')
    time.sleep(4)

print('Before accept screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Use real CDP mouse click on the visible Accept button inside guest-tos
pos = ev(r'''(function(){
  const gt = document.querySelector('guest-tos-element');
  if (gt && gt.shadowRoot) {
    const b = gt.shadowRoot.querySelector('cr-button');
    if (b) { const r = b.getBoundingClientRect(); if (r.width > 30) return {x: r.x+r.width/2, y: r.y+r.height/2}; }
  }
  return {x: 300, y: 819};
})()''')
# pick the button with y > 500 (not Back at y=91)
pos_all = ev(r'''(function(){
  const out = [];
  function w(r, d) {
    if (d > 20) return;
    for (const e of r.querySelectorAll('*')) {
      if (e.shadowRoot) w(e.shadowRoot, d+1);
      if (e.tagName === 'CR-BUTTON') {
        const rc = e.getBoundingClientRect();
        if (rc.width > 40 && rc.y > 600) out.push({x: rc.x+rc.width/2, y: rc.y+rc.height/2, t: (e.innerText||'').trim()});
      }
    }
  }
  w(document, 0);
  return out;
})()''')
print('Accept button candidates:', pos_all, flush=True)

ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=5).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
if pos_all:
    x, y = pos_all[0]['x'], pos_all[0]['y']
    m.cdp_call(ws, 1, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'buttons': 1, 'clickCount': 1})
    time.sleep(0.08)
    m.cdp_call(ws, 2, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'buttons': 0, 'clickCount': 1})
    print(f'Clicked ({x},{y})', flush=True)
ws.close()

for i in range(10):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] URL/screen: {u}', flush=True)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 5 /tmp/mounter_direct_err.log 2>/dev/null; mount | grep -E "chronos|cryptohome" | head -n 5', timeout=12)
    st = so.read().decode('utf-8', 'replace').strip()
    c.close()
    print('   mounter/mount state:\n', st or '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('LEFT OOBE -> ENTERED GUEST DESKTOP!', flush=True)
        break
