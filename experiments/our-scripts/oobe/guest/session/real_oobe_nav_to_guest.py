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

srv = S(('127.0.0.1', 19392), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev(expr):
    for _ in range(3):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19392/json', timeout=3).read())
            t = next((z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', '')), None)
            if not t:
                return 'NO_OOBE:' + str([z.get('url') for z in ts if z.get('type') == 'page'])
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19392'))
            ws.settimeout(4)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception as e:
            time.sleep(1)
    return 'EVAL_ERR'

cur = ev('window.OobeAPI.getCurrentScreenName()')
print('Start screen:', cur, flush=True)

# Step by step real OOBE navigation: connect -> click Get started -> network-selection
if cur == 'connect':
    print('Clicking Get started:', ev('try { window.OobeAPI.screens.WelcomeScreen.nextButton.click(); "ok" } catch(e){ String(e) }'), flush=True)
    time.sleep(4)
print('Screen after welcome:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# On network-selection, to skip network connection without WiFi password, use advanceToScreen('offline-login') or advanceToScreen('gaia') or click Next after enabling offline demo mode?
# In ChromeOS OOBE, advanceToScreen('error-message') worked earlier! Let's check why earlier advanceToScreen failed with undefined: because target was a different page (e.g. welcome sub-iframe) or OOBE reloaded!
# Let's list all targets and find the MAIN oobe page with window.OobeAPI present!
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19392/json', timeout=4).read())
for z in ts:
    if z.get('type') == 'page':
        print('Target:', z.get('id'), z.get('url'), flush=True)

# Try advanceToScreen('offline-login') or 'user-creation' or 'error-message' on current main oobe page:
r_adv = ev('try { window.OobeAPI.advanceToScreen("offline-login"); "ok-offline" } catch(e) { "err: " + String(e) }')
print('advanceToScreen(offline-login):', r_adv, flush=True)
time.sleep(4)
print('Screen now:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

# Try 'error-message' and list links/buttons on THAT screen:
ev('try { window.OobeAPI.advanceToScreen("error-message"); } catch(e){}')
time.sleep(4)
print('Screen now:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
print('Links on screen:', ev(r'''(function(){
  const out = [];
  (function w(r, d){ if(d>20) return; for(const el of r.querySelectorAll('*')){ if(el.shadowRoot) w(el.shadowRoot, d+1); if(el.tagName==='A' || el.tagName==='BUTTON' || el.tagName==='CR-BUTTON'){ const rc=el.getBoundingClientRect(); if(rc.width>20 && rc.height>10) out.push(el.tagName+'#'+el.id+' "'+(el.innerText||'').trim().slice(0,30)+'"'); } } })(document,0);
  return out.join(' | ');
})()'''), flush=True)
