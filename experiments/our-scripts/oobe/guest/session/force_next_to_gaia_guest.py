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

srv = S(('127.0.0.1', 19384), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev(expr):
    for _ in range(3):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19384/json', timeout=3).read())
            t = next((z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', '')), None)
            if not t:
                return 'NO_OOBE_PAGE'
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19384'))
            ws.settimeout(4)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                res = r.get('result', {}).get('result', {}).get('value', r)
                return res
            finally:
                ws.close()
        except Exception as e:
            time.sleep(1)
    return 'EVAL_ERR'

print('Screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Step 1: Force NetworkScreen.nextButton.enabled = true & click it (uses real OOBE button handler logic, which calls controller->Next()!)
r1 = ev(r'''(function(){
  try {
    // Find the Polymer CR-BUTTON for Next on the page and clear disabled attribute on both wrapper and inner button
    const btnObj = window.OobeAPI.screens.NetworkScreen.nextButton;
    // nextButton is a C++ wrapper or DOM proxy? Check its type and click the actual DOM cr-button via DOM query!
    function findBtn(root, d) {
      if (d>20) return null;
      for (const el of root.querySelectorAll('*')) {
        if (el.shadowRoot) { const f = findBtn(el.shadowRoot, d+1); if (f) return f; }
        if ((el.tagName === 'CR-BUTTON' || el.tagName === 'BUTTON') && (el.innerText||'').trim() === 'Next') {
          const r = el.getBoundingClientRect();
          if (r.width > 30) return el;
        }
      }
      return null;
    }
    const domBtn = findBtn(document, 0);
    if (domBtn) {
      domBtn.removeAttribute('disabled');
      domBtn.disabled = false;
      if (domBtn.shadowRoot) {
        const inner = domBtn.shadowRoot.querySelector('button');
        if (inner) { inner.disabled = false; inner.removeAttribute('disabled'); inner.click(); return 'clicked inner shadow button'; }
      }
      domBtn.click();
      return 'clicked domBtn';
    }
    return 'no dom Next button found';
  } catch(e) { return 'EXC: ' + String(e); }
})()''')
print('Force click Next:', r1, flush=True)
time.sleep(5)
print('Screen after Next:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
