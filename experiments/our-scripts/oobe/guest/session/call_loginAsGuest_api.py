import paramiko, json, time, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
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

srv = S(('127.0.0.1', 19397), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19397/json', timeout=5).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19397'))


def ev(expr, i=[0]):
    i[0] += 1
    r = m.cdp_call(ws, i[0], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)


print('loginAsGuest signature:', ev('window.OobeAPI.loginAsGuest.toString().slice(0, 300)'), flush=True)
print('Calling loginAsGuest():', ev('try { window.OobeAPI.loginAsGuest(); "called" } catch(e) { String(e) }'), flush=True)

for i in range(15):
    time.sleep(3)
    # Check URL via HTTP /json (simple non-websocket HTTP request, never fails even during page reload!)
    try:
        ts2 = json.loads(urllib.request.urlopen('http://127.0.0.1:19397/json', timeout=4).read())
        urls = [z.get('url') for z in ts2 if z.get('type') == 'page']
        print(f'[{i}] page urls: {urls}', flush=True)
    except Exception as e:
        print(f'[{i}] http json err: {type(e).__name__}', flush=True)

    # Check mounts & cryptohome logs via SSH
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|/home/.shadow|dm-"; ls -la /run/namespaces/; grep -E "mnt_chrome|ephemeral|namespace" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   system:', st.replace('\n', ' | ')[:500], flush=True)
