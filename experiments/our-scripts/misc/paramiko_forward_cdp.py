import paramiko, json, time, sys
from http.server import BaseHTTPRequestHandler
import threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
transport = c.get_transport()

# Start local HTTP + WebSocket forwarder on 127.0.0.1:19399 forwarding every connection via paramiko direct-tcpip to 127.0.0.1:9229
class H(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            chan = transport.open_channel('direct-tcpip', ('127.0.0.1', 9229), self.request.getpeername())
        except Exception:
            return
        try:
            while True:
                r, _, _ = select.select([self.request, chan], [], [], 10)
                if self.request in r:
                    d = self.request.recv(4096)
                    if not d: break
                    chan.sendall(d)
                if chan in r:
                    d = chan.recv(4096)
                    if not d: break
                    self.request.sendall(d)
        except Exception:
            pass
        finally:
            chan.close()
            try: self.request.close()
            except Exception: pass

class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

srv = S(('127.0.0.1', 19399), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

import urllib.request
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19399/json', timeout=5).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws_url = t['webSocketDebuggerUrl'].replace(':9229', ':19399')
ws = m.ws_connect(ws_url)


def ev(expr, i=[0]):
    i[0] += 1
    r = m.cdp_call(ws, i[0], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)


print('Current screen:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
print('NetworkScreen state (online/networkState/Next disabled):', ev(r'''
(function(){
  try {
    const ns = window.OobeAPI.screens.NetworkScreen;
    const nb = ns.nextButton;
    return JSON.stringify({
      online: navigator.onLine,
      nextExists: !!nb,
      nextDisabled: nb ? nb.disabled : null,
      isNextVisible: nb ? nb.offsetParent !== null : null
    });
  } catch(e) { return String(e); }
})()
'''), flush=True)

# Use OOBE API's own flow controller to simulate network connected & skip login!
print('Checking OobeAPI methods:', ev('Object.getOwnPropertyNames(Object.getPrototypeOf(window.OobeAPI)).join(",")'), flush=True)
