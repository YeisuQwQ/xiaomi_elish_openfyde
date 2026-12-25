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

srv = S(('127.0.0.1', 19386), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request


def find_oobe_target():
    for _ in range(10):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19386/json', timeout=3).read())
            for z in ts:
                if z.get('type') == 'page' and 'oobe' in z.get('url', ''):
                    # verify OobeAPI exists on it
                    ws = m.ws_connect(z['webSocketDebuggerUrl'].replace(':9229', ':19386'))
                    ws.settimeout(3)
                    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'typeof window.OobeAPI !== "undefined" ? window.OobeAPI.getCurrentScreenName() : "NO_API"', 'returnByValue': True})
                    ws.close()
                    v = r.get('result', {}).get('result', {}).get('value')
                    if v and v not in ('NO_API', None):
                        return z, v
        except Exception:
            pass
        time.sleep(1.5)
    return None, None


# Step 1: Check current screen (after previous advanceToScreen call!)
target, cur = find_oobe_target()
print('After previous jump, current target screen =', cur, flush=True)

# Step 2: If on error-message, click error-guest-signin-link (catch EOF gracefully)
if cur == 'error-message':
    try:
        ws = m.ws_connect(target['webSocketDebuggerUrl'].replace(':9229', ':19386'))
        ws.settimeout(5)
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': r'''(function(){
          function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
          const l = fl(document,0); if(l){ l.click(); return "clicked guest link"; } return "notfound";
        })()''', 'returnByValue': True})
        print('guest link result:', r.get('result', {}).get('result', {}).get('value'), flush=True)
        ws.close()
    except Exception as e:
        print('guest link click caused page nav (expected):', type(e).__name__, flush=True)
    time.sleep(4)

# Step 3: Check screen now and click GuestTos nextButton
target, cur = find_oobe_target()
print('Before accept target screen =', cur, flush=True)
if cur == 'guest-tos' or (cur and 'guest' in cur):
    try:
        ws = m.ws_connect(target['webSocketDebuggerUrl'].replace(':9229', ':19386'))
        ws.settimeout(5)
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked accept"', 'returnByValue': True})
        print('accept result:', r.get('result', {}).get('result', {}).get('value'), flush=True)
        ws.close()
    except Exception as e:
        print('accept click caused page transition:', type(e).__name__, flush=True)

# Monitor for 45 seconds to see if it enters session or returns to connect/network-selection, and grab exact logs
for i in range(15):
    time.sleep(3)
    target, cur = find_oobe_target()
    print(f'[{i}] current OOBE screen = {cur}', flush=True)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 6; ls -la /home/.shadow | head -n 6; grep -iE "vault|login|session|PrepareGuest|error_id|cryptohome|StartSession" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   sys: ' + st.replace('\n', ' | ')[:600], flush=True)
