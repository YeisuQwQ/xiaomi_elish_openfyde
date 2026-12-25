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
                r, _, _ = select.select([self.request, chan], [], [], 20)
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

srv = S(('127.0.0.1', 19389), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19389/json', timeout=4).read())
t = next(z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe'))
print('Connected to target:', t['id'], t['url'], flush=True)

ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19389'))
ws.settimeout(60)

# Single continuous in-page async flow:
# 1. Click visible "Get started" button in Shadow DOM (we know it's there, we saw it!)
# 2. Wait for network-selection
# 3. Try advanceToScreen('error-message') (we know earlier advanceToScreen('error-message') DID work and led to error-guest-signin-link clicked!)
# 4. Click error-guest-signin-link -> guest-tos -> click GuestTosScreen.nextButton
inpage_js = r'''
(async function(){
  const log = [];
  const sleep = (ms) => new Promise(r => setTimeout(r, ms));
  function findEl(pred) {
    const q = [document];
    let depth = 0;
    while (q.length && depth < 5000) {
      const root = q.shift();
      depth++;
      for (const el of root.querySelectorAll('*')) {
        if (pred(el)) return el;
        if (el.shadowRoot) q.push(el.shadowRoot);
      }
    }
    return null;
  }
  try {
    log.push('start=' + window.OobeAPI.getCurrentScreenName());
    // Click Get started button directly via text match
    const btnStart = findEl(el => {
      if (el.getBoundingClientRect().width < 40) return false;
      const t = (el.innerText || '').trim();
      return (t === 'Get started' || t === '开始使用') && (el.tagName === 'BUTTON' || el.tagName === 'CR-BUTTON' || el.getAttribute('role') === 'button');
    });
    if (btnStart) { btnStart.click(); log.push('clicked Get started'); }
    await sleep(4000);
    log.push('after start=' + window.OobeAPI.getCurrentScreenName());

    // Advance to error-message
    if (window.OobeAPI && typeof window.OobeAPI.advanceToScreen === 'function') {
      window.OobeAPI.advanceToScreen('error-message');
      log.push('called advanceToScreen(error-message)');
    }
    await sleep(4000);
    log.push('now screen=' + window.OobeAPI.getCurrentScreenName());

    const guestLink = findEl(el => el.id === 'error-guest-signin-link');
    if (guestLink) { guestLink.click(); log.push('clicked guest link'); }
    else { log.push('guest link NOT found'); }
    await sleep(4000);
    log.push('before accept screen=' + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : 'no-api'));

    if (window.OobeAPI && window.OobeAPI.screens && window.OobeAPI.screens.GuestTosScreen) {
      window.OobeAPI.screens.GuestTosScreen.nextButton.click();
      log.push('clicked GuestTos nextButton');
    }
  } catch (e) {
    log.push('EXCEPTION: ' + String(e));
  }
  return log.join(' | ');
})()
'''

try:
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': inpage_js, 'returnByValue': True, 'awaitPromise': True})
    print('In-page sequence result:', r.get('result', {}).get('result', {}).get('value', r), flush=True)
except Exception as e:
    print('In-page ws error (page may have closed due to login):', type(e).__name__, flush=True)
finally:
    try: ws.close()
    except Exception: pass

# Monitor login result for 30s
for i in range(10):
    time.sleep(3)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 6; ps -eo comm | grep -E "session_manager|chrome" | sort | uniq -c; grep -iE "login|vault|PrepareGuest|session|UserLoggedIn|MountGuest|ephemeral" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 5', timeout=8)
    print(f'[{i}] state:\n' + so.read().decode('utf-8', 'replace')[-700:], flush=True)
