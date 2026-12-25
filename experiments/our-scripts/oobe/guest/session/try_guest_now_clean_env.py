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

srv = S(('127.0.0.1', 19394), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev_fresh(expr):
    for _ in range(2):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19394/json', timeout=3).read())
            pages = [z for z in ts if z.get('type') == 'page']
            t = next((z for z in pages if 'oobe' in z.get('url', '')), None)
            if not t:
                return 'NO_OOBE_URL:' + (pages[0]['url'] if pages else 'none')
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19394'))
            ws.settimeout(3)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception:
            time.sleep(1)
    return 'EVAL_ERR'

print('Current screen:', ev_fresh('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

# First navigate to guest-tos and click nextButton (standard UI path)
ev_fresh('try { window.OobeAPI.advanceToScreen("error-message"); } catch(e){}')
time.sleep(3)
r = ev_fresh(r'''(function(){
  function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
  const l = fl(document,0); if(l){ l.click(); return "clicked"; } return "notfound";
})()''')
print('guest link click:', r, flush=True)
time.sleep(3)
print('screen before accept:', ev_fresh('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
print('accept click:', ev_fresh('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked" } catch(e){ String(e) }'), flush=True)

for i in range(16):
    time.sleep(4)
    u = ev_fresh('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "session-active")')
    print(f'[{i}] {u}', flush=True)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-"; tail -n 15 /var/log/ui/ui.LATEST 2>/dev/null | grep -iE "vault|login|session|error|mount" | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   sys: ' + st.replace('\n', ' | ')[:500], flush=True)
    if isinstance(u, str) and u.startswith('NO_OOBE_URL:chrome://') is False and 'chrome://oobe' not in u and u != 'EVAL_ERR':
        print('🎉 ENTERED GUEST DESKTOP!', flush=True)
        break
