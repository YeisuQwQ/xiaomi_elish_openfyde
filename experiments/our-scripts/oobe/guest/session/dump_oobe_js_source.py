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

srv = S(('127.0.0.1', 19380), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19380/json', timeout=4).read())
t = next(z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19380'))
ws.settimeout(6)

r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'String(window.Oobe).slice(0,1500) + " ||| " + String(window.OobeAPI.advanceToScreen)', 'returnByValue': True})
print('JS source:', r.get('result', {}).get('result', {}).get('value'), flush=True)
ws.close()
c.close()
