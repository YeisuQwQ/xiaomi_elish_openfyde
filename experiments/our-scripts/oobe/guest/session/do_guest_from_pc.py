import json
import sys
import time
import urllib.request
import subprocess
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Ensure clean forward on 19298
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19298'], creationflags=0x08000000)
time.sleep(3)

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


print('1. Current screen:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
print('2. advanceToScreen error-message:', ev('window.OobeAPI.advanceToScreen("error-message"); "ok"'), flush=True)
time.sleep(3)
print('   screen now:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Click error-guest-signin-link
js_link = '''(function(){
  function findLink(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findLink(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = findLink(document, 0);
  if (l) { l.click(); return 'clicked link'; }
  return 'not found';
})()'''
print('3. guest link:', ev(js_link), flush=True)
time.sleep(4)
print('   screen now:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Click accept inside guest-tos (use proper coordinates via Input.dispatchTouchEvent on its inner shadow button!)
pos_js = r'''(function(){
  const gt = document.querySelector('guest-tos-element');
  if (gt && gt.shadowRoot) {
    const btn = gt.shadowRoot.querySelector('#acceptButton cr-button, cr-button#button, oobe-next-button');
    if (btn) {
      const r = btn.getBoundingClientRect();
      return JSON.stringify({x: r.x + r.width/2, y: r.y + r.height/2});
    }
  }
  // fallback: find any visible cr-button near bottom with text Accept
  let found = null;
  function w(root, d) {
    if (d > 20 || found) return;
    for (const e of root.querySelectorAll('*')) {
      if (e.shadowRoot) w(e.shadowRoot, d+1);
      if (e.tagName === 'CR-BUTTON') {
        const r = e.getBoundingClientRect();
        if (r.width > 50 && r.y > 600 && (e.innerText||'').includes('Accept')) found = {x: r.x+r.width/2, y: r.y+r.height/2};
      }
    }
  }
  w(document, 0);
  return JSON.stringify(found || {err: 'none'});
})()'''
pos = ev(pos_js)
print('4. accept button pos:', pos, flush=True)

# Tap via CDP Input.dispatchTouchEvent at exact pos
try:
    p = json.loads(pos) if isinstance(pos, str) else {}
    if 'x' in p:
        ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=5).read())
        t = next(z for z in ts if z.get('type') == 'page')
        ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
        m.cdp_call(ws, 10, 'Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': p['x'], 'y': p['y']} ]})
        time.sleep(0.06)
        m.cdp_call(ws, 11, 'Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        m.cdp_call(ws, 12, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': p['x'], 'y': p['y'], 'button': 'left', 'clickCount': 1})
        m.cdp_call(ws, 13, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': p['x'], 'y': p['y'], 'button': 'left', 'clickCount': 1})
        ws.close()
        print('   Tapped at pos via Input events', flush=True)
except Exception as e:
    print('   tap err', e, flush=True)

for i in range(8):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] URL/screen: {u}', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('LEFT OOBE -> IN DESKTOP SESSION!', flush=True)
        break

print('=== Mounts & cryptohome mounter stderr ===\n', ssh_check('mount | grep -E "cryptohome|home/chronos" | head -n 8; ls -la /tmp/*.log | grep -i mounter; tail -n 5 /tmp/nsm-err.log 2>/dev/null'))
