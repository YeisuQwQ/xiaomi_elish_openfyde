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

srv = S(('127.0.0.1', 19387), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

# Enumerate ALL page targets and check which ones have window.OobeAPI.advanceToScreen!
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19387/json', timeout=4).read())
print('All page targets:')
good_targets = []
for z in ts:
    if z.get('type') != 'page':
        continue
    u = z.get('url', '')
    ws = None
    try:
        ws = m.ws_connect(z['webSocketDebuggerUrl'].replace(':9229', ':19387'))
        ws.settimeout(4)
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'typeof window.OobeAPI !== "undefined" ? Object.keys(window.OobeAPI).length + ":" + window.OobeAPI.getCurrentScreenName() : "NO_OOBE_API"', 'returnByValue': True})
        val = r.get('result', {}).get('result', {}).get('value')
        print(f'  target {z.get("id")} url={u[:50]} -> OobeAPI={val}', flush=True)
        if val and 'NO_OOBE_API' not in str(val) and 'ERR' not in str(val):
            good_targets.append((z, val))
    except Exception as e:
        print(f'  target {u[:40]} err: {type(e).__name__}', flush=True)
    finally:
        if ws:
            try: ws.close()
            except Exception: pass

if not good_targets:
    raise SystemExit('No target has window.OobeAPI!')

# Pick target where getCurrentScreenName works (non-network or any with OobeAPI):
target = next((z for z, v in good_targets if 'network' not in str(v)), good_targets[0][0])
print('Using target:', target['id'], target['url'], flush=True)

ws = m.ws_connect(target['webSocketDebuggerUrl'].replace(':9229', ':19387'))
ws.settimeout(10)
i_cnt = [0]
def ev(expr):
    i_cnt[0] += 1
    r = m.cdp_call(ws, i_cnt[0], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)

# Navigate to error-message and click guest link and click GuestTos next, all via the SAME working target!
print('advanceToScreen(error-message):', ev('try { window.OobeAPI.advanceToScreen("error-message"); "ok" } catch(e) { "ERR: " + String(e) }'), flush=True)
time.sleep(3)
print('Screen now:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "undefined"'), flush=True)
print('Click error-guest-signin-link:', ev(r'''(function(){
  function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
  const l = fl(document,0); if(l){ l.click(); return "clicked"; } return "notfound";
})()'''), flush=True)
time.sleep(3)
print('Screen before accept:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "undefined"'), flush=True)
print('Accept click:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked" } catch(e){ String(e) }'), flush=True)

for k in range(18):
    time.sleep(3)
    # Use fresh WS each time on the same target id (target id persists across same-tab navigation)
    try:
        ws_k = m.ws_connect(target['webSocketDebuggerUrl'].replace(':9229', ':19387'))
        ws_k.settimeout(4)
        rk = m.cdp_call(ws_k, 1, 'Runtime.evaluate', {'expression': 'location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "SESSION_NO_OOBE")', 'returnByValue': True})
        ws_k.close()
        u = rk.get('result', {}).get('result', {}).get('value')
    except Exception as e:
        u = 'WS_TRANSITION:' + type(e).__name__
    print(f'[{k}] {u}', flush=True)

    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral" | head -n 5; tail -n 60 /var/log/ui/ui.LATEST 2>/dev/null | grep -iE "guest|login|vault|PrepareGuest|session_manager|StartSession" | tail -n 4', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   log: ' + st.replace('\n', ' | ')[:500], flush=True)

    if isinstance(u, str) and 'chrome://oobe' not in u and u != 'EVAL_ERR':
        # Confirm it's a user session by checking /home/chronos/user mount or session process
        _, so2, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos/user"; ps -eo args | grep -E "login-profile|user-data-dir|login-manager" | grep -v grep | head -n 3', timeout=6)
        chk = so2.read().decode('utf-8', 'replace').strip()
        print('   session check: ' + chk[:300], flush=True)
