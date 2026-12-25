import paramiko, json, time, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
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

srv = S(('127.0.0.1', 19398), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19398/json', timeout=5).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19398'))


def ev(expr, i=[0]):
    i[0] += 1
    r = m.cdp_call(ws, i[0], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)


print('OobeAPI own keys:', ev('Object.keys(window.OobeAPI).join(",")'), flush=True)
print('OobeAPI proto chain methods:', ev('''(function(){
  let out=[]; let p=window.OobeAPI;
  while(p && p!==Object.prototype){ out.push(...Object.getOwnPropertyNames(p)); p=Object.getPrototypeOf(p); }
  return Array.from(new Set(out)).join(",");
})()'''), flush=True)

# Click Get started on connect screen via real click on button:
print('Click Get started:', ev(r'''(function(){
  function findBtn(root, d) {
    if (d>20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.tagName==='CR-BUTTON' || el.tagName==='BUTTON') {
        const txt = (el.innerText||el.textContent||'').trim();
        const r = el.getBoundingClientRect();
        if (r.width > 50 && r.height > 25 && txt && txt.length < 40) {
          if (txt.includes('Get started') || txt.includes('开始') || txt.includes('Continue')) return el;
        }
      }
      if (el.shadowRoot) { const f = findBtn(el.shadowRoot, d+1); if (f) return f; }
    }
    return null;
  }
  const b = findBtn(document, 0);
  if (b) { b.click(); return 'clicked: ' + b.innerText.trim(); }
  return 'no button found';
})()'''), flush=True)

time.sleep(4)
print('Screen now:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Check network status & available guest links on network-selection screen:
print('Visible elements on screen:', ev(r'''(function(){
  const out = [];
  (function walk(root, d){
    if (d>20) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const r = el.getBoundingClientRect();
      if (r.width < 20 || r.height < 12) continue;
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      if (el.tagName==='CR-BUTTON' || el.tagName==='A' || el.tagName==='OFC-BUTTON' || el.id.toLowerCase().includes('guest') || el.id.toLowerCase().includes('skip')) {
        out.push(el.tagName + '#' + el.id + ' "' + (el.innerText||'').trim().slice(0,30) + '" disabled=' + !!el.disabled);
      }
    }
  })(document, 0);
  return out.slice(0, 30).join(' | ');
})()'''), flush=True)
