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

srv = S(('127.0.0.1', 19379), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request


def run_on_oobe(expr, timeout=6):
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19379/json', timeout=4).read())
    t = next((z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe')), None)
    if not t:
        return 'NO_OOBE:' + str([z.get('url') for z in ts if z.get('type') == 'page'])
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19379'))
    ws.settimeout(timeout)
    try:
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r.get('result', {}).get('result', {}).get('value', r)
    finally:
        ws.close()


try:
    # Set Oobe.readyForTesting = true, then call skipToLoginForTesting via chrome.send directly (async fire-and-forget so no ws EOF crash)
    r = run_on_oobe(r'''(function(){
      if (window.Oobe) window.Oobe.readyForTesting = true;
      window.chrome.send("OobeTestApi.skipToLoginForTesting");
      return "sent skipToLoginForTesting, ready=" + (window.Oobe && window.Oobe.readyForTesting);
    })()''', timeout=3)
    print('skipToLogin result:', r, flush=True)
except Exception as e:
    print('skipToLogin triggered nav:', type(e).__name__, flush=True)

time.sleep(5)
try:
    print('Screen after skipToLogin:', run_on_oobe('window.OobeAPI.getCurrentScreenName()'), flush=True)
except Exception as e:
    print('Screen check err:', type(e).__name__, flush=True)

# Now trigger guest login via official chrome.send("OobeTestApi.loginAsGuest") OR click guest button on login page:
try:
    r = run_on_oobe(r'''(function(){
      // Find browse as guest button on Gaia/login screen and click it (real UI element, works in production too!)
      function fl(root, d) {
        if (d>20) return null;
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) { const f = fl(el.shadowRoot, d+1); if (f) return f; }
          const t = (el.innerText||'').trim();
          const id = el.id||'';
          const rc = el.getBoundingClientRect();
          if (rc.width > 40 && rc.height > 15 && (/guest/i.test(id) || /Browse as guest|浏览.*访客/i.test(t)) && t.length < 40) return el;
        }
        return null;
      }
      const b = fl(document, 0);
      if (b) { b.click(); return 'clicked UI guest btn: ' + b.id + ' "' + b.innerText.trim() + '"'; }
      // Fallback: official test message loginAsGuest
      window.chrome.send("OobeTestApi.loginAsGuest");
      return 'sent chrome.send(OobeTestApi.loginAsGuest)';
    })()''', timeout=4)
    print('Guest trigger result:', r, flush=True)
except Exception as e:
    print('Guest trigger caused page transition:', type(e).__name__, flush=True)

# Monitor for 45s: page URLs + mounts + login error messages
for i in range(15):
    time.sleep(3)
    try:
        ts2 = json.loads(urllib.request.urlopen('http://127.0.0.1:19379/json', timeout=3).read())
        urls = [z.get('url') for z in ts2 if z.get('type') == 'page' and not z.get('url', '').startswith('chrome-extension://') and not z.get('url', '').startswith('data:')]
        print(f'[{i}] page urls: {urls}', flush=True)
    except Exception:
        print(f'[{i}] json fetch err', flush=True)

    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 5; grep -iE "vault|login|PrepareGuest|UserDataAuth|cryptohome|error_id|StartSession|mountpoints" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   log: ' + st.replace('\n', ' | ')[:650], flush=True)
