import paramiko, json, sys, threading, socketserver, select, time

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

srv = S(('127.0.0.1', 19381), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19381/json', timeout=4).read())
t = next(z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19381'))
ws.settimeout(6)

r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': r'''(function(){
  const out = {};
  for (const g of ['Oobe', 'login']) {
    if (!window[g]) continue;
    const methods = [];
    let p = window[g];
    for (let lv=0; lv<3 && p; lv++) {
      for (const k of Object.getOwnPropertyNames(p)) {
        if (typeof window[g][k] === 'function') methods.push(k);
      }
      p = Object.getPrototypeOf(p);
    }
    out[g] = Array.from(new Set(methods)).join(',');
  }
  // Also inspect Oobe object own keys / screens
  if (window.Oobe) out.oobeOwnKeys = Object.keys(window.Oobe).slice(0,30).join(',');
  return out;
})()''', 'returnByValue': True})
print(json.dumps(r.get('result', {}).get('result', {}).get('value'), indent=2, ensure_ascii=False), flush=True)
ws.close()
c.close()
