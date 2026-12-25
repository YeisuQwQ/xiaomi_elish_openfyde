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

srv = S(('127.0.0.1', 19390), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev(expr):
    for _ in range(3):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19390/json', timeout=3).read())
            t = next((z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', '')), None)
            if not t:
                return 'NO_OOBE_PAGE'
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19390'))
            ws.settimeout(4)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception:
            time.sleep(1)
    return 'EVAL_ERR'

print('Initial screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
print('OobeAPI.loginAsGuest defined here?', ev('typeof (window.OobeAPI && window.OobeAPI.loginAsGuest)'), flush=True)

# Try clicking Get started -> network-selection -> advanceToScreen via OobeAPI
print('Click welcome next:', ev('try { window.OobeAPI.screens.WelcomeScreen.nextButton.click(); "ok" } catch(e){ String(e) }'), flush=True)
time.sleep(4)
print('Screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Navigate to login/gaia screen via advanceToScreen
print('advanceToScreen(gaia):', ev('try { window.OobeAPI.advanceToScreen("gaia"); "ok" } catch(e){ String(e) }'), flush=True)
time.sleep(5)
print('Screen now:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
print('OobeAPI type on new screen:', ev('typeof window.OobeAPI'), flush=True)

# On gaia screen there IS a guest login link ("Browse as guest")! Find and click it!
print('Click guest button on gaia:', ev(r'''(function(){
  function fl(root, d) {
    if (d>20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) { const r = fl(el.shadowRoot, d+1); if (r) return r; }
      const id = (el.id || '').toLowerCase();
      const txt = (el.innerText || '').trim().toLowerCase();
      const rc = el.getBoundingClientRect();
      if (rc.width > 30 && rc.height > 10 && (id.includes('guest') || txt === 'browse as guest' || txt.includes('浏览为访客') || txt.includes('访客身份'))) {
        return el;
      }
    }
    return null;
  }
  const l = fl(document, 0);
  if (l) { l.click(); return 'clicked ' + l.tagName + '#' + l.id + ' "' + l.innerText.trim().slice(0,25) + '"'; }
  return 'no guest button found';
})()'''), flush=True)

for i in range(16):
    time.sleep(4)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "session")')
    print(f'[{i}] {u}', flush=True)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 6; tail -n 30 /var/log/ui/ui.LATEST 2>/dev/null | grep -iE "guest|login|vault|session|oobe|error" | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   log: ' + st.replace('\n', ' | ')[:500], flush=True)
