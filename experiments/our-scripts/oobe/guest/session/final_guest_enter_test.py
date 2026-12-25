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

srv = S(('127.0.0.1', 19391), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev(expr):
    for _ in range(3):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19391/json', timeout=3).read())
            pages = [z for z in ts if z.get('type') == 'page']
            t = next((z for z in pages if 'oobe' in z.get('url', '')), None)
            if not t:
                # Return current visible chrome page url (means session started or different screen)
                non_ext = [z.get('url') for z in pages if not z.get('url', '').startswith('chrome-extension://') and not z.get('url', '').startswith('data:')]
                return 'NO_OOBE_ACTIVE_PAGES=' + str(non_ext)
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19391'))
            ws.settimeout(4)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception:
            time.sleep(1)
    return 'EVAL_ERR'

print('Screen:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

# Use official test API loginAsGuest via setTimeout fire-and-forget so ws doesn't break script
r = ev('(function(){ try { setTimeout(function(){ window.OobeAPI.loginAsGuest(); }, 50); return "scheduled-ok"; } catch(e){ return String(e); } })()')
print('loginAsGuest scheduled:', r, flush=True)

for i in range(20):
    time.sleep(4)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "SESSION_NO_OOBE_API")')
    print(f'[{i}] {u}', flush=True)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 6; ls -la /home/.shadow/ | head -n 8; grep -iE "login|vault|session|PrepareGuest|error_id|StartSession|Mount" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 4', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st and i % 2 == 0:
        print('   state:\n' + st[-600:], flush=True)
    if isinstance(u, str) and u != 'EVAL_ERR' and 'chrome://oobe' not in u:
        # Verify session_manager has active user (e.g. guest) or chrome URL changed to app
        if 'chrome-extension' not in u[:40] or 'app' in u.lower():
            print('POSSIBLE SESSION TRANSITION DETECTED, continuing to confirm...', flush=True)
