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

srv = S(('127.0.0.1', 19396), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev_fresh(expr):
    for attempt in range(3):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19396/json', timeout=4).read())
            pages = [z for z in ts if z.get('type') == 'page']
            t = next((z for z in pages if 'oobe' in z.get('url', '')), pages[0] if pages else None)
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19396'))
            ws.settimeout(4)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception as e:
            time.sleep(1.5)
    return 'EVAL_ERR'


print('Current screen:', ev_fresh('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
# Use official UI flow to GuestTos then click nextButton (which is the real user path rather than skipToLogin):
print('advanceToScreen(error-message):', ev_fresh('try { window.OobeAPI.advanceToScreen("error-message"); "ok" } catch(e) { String(e) }'), flush=True)
time.sleep(3)
print('Click error-guest-signin-link:', ev_fresh(r'''(function(){
  function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
  const l = fl(document,0); if(l){ l.click(); return "clicked"; } return "notfound on screen " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "?");
})()'''), flush=True)
time.sleep(3)
print('Screen before accept:', ev_fresh('window.OobeAPI.getCurrentScreenName()'), flush=True)
print('Accept click:', ev_fresh('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked" } catch(e) { String(e) }'), flush=True)

for i in range(20):
    time.sleep(4)
    u = ev_fresh('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] page: {u}', flush=True)

    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-"; tail -n 15 /tmp/chd_stderr2.log 2>/dev/null', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   CHD STDERR/MOUNT:\n' + st[-900:], flush=True)
    if isinstance(u, str) and 'chrome://oobe' not in u and u != 'NO_PAGE':
        print('SUCCESS! ENTERED GUEST DESKTOP! url=', u, flush=True)
        break
