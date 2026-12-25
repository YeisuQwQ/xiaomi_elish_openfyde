import paramiko, json, time, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
transport = c.get_transport()

class H(socketserver.BaseRequestHandler):
    def handle(self):
        try: chan = transport.open_channel('direct-tcpip', ('127.0.0.1', 9229), self.request.getpeername())
        except Exception: return
        try:
            while True:
                r, _, _ = select.select([self.request, chan], [], [], 15)
                if self.request in r:
                    d = self.request.recv(8192)
                    if not d: break
                    chan.sendall(d)
                if chan in r:
                    d = chan.recv(8192)
                    if not d: break
                    self.request.sendall(d)
        except Exception: pass
        finally:
            chan.close()
            try: self.request.close()
            except Exception: pass

class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

srv = S(('127.0.0.1', 19383), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def new_oobe_ws():
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19383/json', timeout=4).read())
    t = next(z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe'))
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19383'))
    ws.settimeout(5)
    return ws


def ev(ws, expr, i=[100]):
    i[0] += 1
    r = m.cdp_call(ws, i[0], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)


def real_click(ws, x, y, i=[200]):
    i[0] += 1
    m.cdp_call(ws, i[0], 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
    time.sleep(0.1)
    i[0] += 1
    m.cdp_call(ws, i[0], 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})


def log_size():
    _, so, _ = c.exec_command('wc -l /var/log/ui/ui.LATEST | awk "{print $1}"', timeout=5)
    return int(so.read().decode().strip() or 0)


def log_delta(n):
    _, so, _ = c.exec_command(f'tail -n +{n+1} /var/log/ui/ui.LATEST | grep -v "camera_hal_delegate" | tail -n 40', timeout=6)
    return so.read().decode('utf-8', 'replace')


# Step 1: currently on network-selection or connect? If network-selection, look at DOM structure of Next button and page handlers to see how offline skip works in ChromeOS R150!
ws = new_oobe_ws()
info = ev(ws, r'''(function(){
  // Inspect OOBE controller object for offline/guest methods!
  const keys = [];
  // Check Polymer app element
  const app = document.querySelector('oobe-app') || document.querySelector('oobe-visitor') || document.body.firstElementChild;
  function collectProps(o, prefix) {
    if (!o) return;
    let p = o;
    for (let lv=0; lv<3 && p; lv++) {
      for (const k of Object.getOwnPropertyNames(p)) {
        if (/screen|flow|next|offline|guest|skip|login|step|oobe|api/i.test(k)) keys.push(prefix+'.'+k);
      }
      p = Object.getPrototypeOf(p);
    }
  }
  collectProps(window, 'win');
  collectProps(window.OobeAPI, 'api');
  return Array.from(new Set(keys)).filter(k => !k.includes('innerHTML')).slice(0, 80);
})()''')
print('OOBE methods/props on window:', info, flush=True)
ws.close()

# Now call window.OobeAPI.screens.NetworkScreen.nextButton via C++ chrome.send('login.NetworkScreen...')? Let's check what message `advanceToScreen` sends by intercepting chrome.send BEFORE calling it!
ws = new_oobe_ws()
print('Interception of chrome.send on advanceToScreen:', ev(ws, r'''(function(){
  const calls = [];
  const origSend = window.chrome && window.chrome.send ? window.chrome.send.bind(window.chrome) : null;
  if (!origSend) return 'no chrome.send';
  window.chrome.send = function(name, args) { calls.push(name + JSON.stringify(args||[])); return origSend(name, args); };
  try { window.OobeAPI.advanceToScreen('error-message'); } catch(e) { calls.push('ERR:'+String(e)); }
  return calls.join(' || ');
})()'''), flush=True)
try:
    ws.close()
except Exception:
    pass

time.sleep(5)
ws2 = new_oobe_ws()
print('Screen after real advanceToScreen:', ev(ws2, 'window.OobeAPI.getCurrentScreenName()'), flush=True)

# Now on error-message (or whatever screen), check links and use REAL Input.dispatchMouseEvent click on the guest link!
# Force logging checkpoint right before click:
n0 = log_size()
print('Log lines before click:', n0, flush=True)

loc = ev(ws2, r'''(function(){
  function fl(root, d) {
    if (d>20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link' || el.id === 'guest-tos-accept' || (el.tagName === 'CR-BUTTON' && (el.innerText||'').toLowerCase().includes('accept'))) return el;
      if (el.shadowRoot) { const r = fl(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = fl(document, 0);
  if (!l) return 'notfound on ' + window.OobeAPI.getCurrentScreenName();
  // scrollIntoView to make sure it is visible in viewport
  l.scrollIntoView({block: 'center'});
  const r = l.getBoundingClientRect();
  return { x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height, id: l.id, txt: (l.innerText||'').trim().slice(0,30) };
})()''')
print('Target element rect:', loc, flush=True)

if isinstance(loc, dict):
    real_click(ws2, loc['x'], loc['y'])
    time.sleep(5)
    print('After real click screen:', ev(ws2, 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

ws2.close()
print('=== LOG DELTA AFTER REAL CLICK ===\n' + log_delta(n0), flush=True)
c.close()
