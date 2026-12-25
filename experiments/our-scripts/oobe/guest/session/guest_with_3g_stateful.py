import paramiko, json, time, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# Ensure mojo & touch & powerd are up and UI healthy before triggering:
cmd0 = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ls -la /run/mojo/service_manager.sock 2>&1 || (mkdir -p /run/mojo; /usr/bin/mojo_service_manager >/tmp/mj.log 2>&1 & sleep 2)
pgrep -x powerd >/dev/null || (/usr/bin/powerd >/tmp/pd.log 2>&1 &)
# Check screen/dri
cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 1
ps -eo comm | grep -E "session_manager|chrome" | head -n 4
'''
_, so, _ = c.exec_command(cmd0, timeout=15)
print('PRE-CHECK:\n' + so.read().decode(), flush=True)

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

srv = S(('127.0.0.1', 19395), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def ev_fresh(expr):
    for _ in range(2):
        try:
            ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19395/json', timeout=3).read())
            t = next((z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', '')), None)
            if not t:
                return 'NO_OOBE_PAGE'
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19395'))
            ws.settimeout(3)
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
                return r.get('result', {}).get('result', {}).get('value', r)
            finally:
                ws.close()
        except Exception:
            time.sleep(1)
    return 'EVAL_ERR'

print('Screen:', ev_fresh('window.OobeAPI.getCurrentScreenName()'), flush=True)
# Call official loginAsGuest (full official OOBE test flow)
try:
    r = ev_fresh('window.OobeAPI.loginAsGuest(); "ok"')
    print('loginAsGuest call:', r, flush=True)
except Exception as e:
    print('loginAsGuest triggered page close (expected):', type(e).__name__, flush=True)

for i in range(15):
    time.sleep(3)
    u = ev_fresh('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "session")')
    print(f'[{i}] page: {u}', flush=True)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-"; tail -n 8 /tmp/chd_clean.err 2>/dev/null | grep -vE "DeviceManagement|EnterpriseOwned"', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   state:\n' + st[-700:], flush=True)
    if u != 'NO_OOBE_PAGE' and u != 'EVAL_ERR' and 'chrome://oobe' not in u:
        print('🎉 GUEST DESKTOP ENTERED SUCCESSFULLY!', flush=True)
        break
