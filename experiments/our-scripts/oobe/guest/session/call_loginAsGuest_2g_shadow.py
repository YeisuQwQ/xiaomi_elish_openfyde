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

srv = S(('127.0.0.1', 19393), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

# First navigate cleanly via advanceToScreen to 'guest-tos' and click real nextButton OR call loginAsGuest():
# Try loginAsGuest() directly right here on connect screen (it is an OOBE test API method handled in browser C++ backend!)
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19393/json', timeout=4).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19393'))
try:
    # Execute fire-and-forget without waiting for return if page closes during call:
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'setTimeout(() => window.OobeAPI.loginAsGuest(), 50); "scheduled"', 'returnByValue': True})
    print('Scheduled loginAsGuest:', r.get('result', {}).get('result', {}).get('value'), flush=True)
finally:
    ws.close()

for i in range(20):
    time.sleep(4)
    # Query /json list of pages via HTTP (safe during reload)
    try:
        ts2 = json.loads(urllib.request.urlopen('http://127.0.0.1:19393/json', timeout=3).read())
        urls = [z.get('url') for z in ts2 if z.get('type') == 'page' and ('chrome' in z.get('url', ''))]
        print(f'[{i}] pages: {urls[:3]}', flush=True)
    except Exception as e:
        print(f'[{i}] json err', flush=True)

    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; mount | grep -E "chronos|dm-|ephemeral|home/.shadow" | head -n 8; grep -iE "vault|guest|PrepareGuest|MountGuest|ephemeral|error_id|StartSession" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 5', timeout=8)
    st = so.read().decode('utf-8', 'replace').strip()
    if st:
        print('   state: ' + st.replace('\n', ' | ')[:600], flush=True)

    # Check if cryptohome vault dirs were created in our new 2.4GB /home/.shadow!
    _, so2, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -la /home/.shadow/ | head -n 10; df -h /home/.shadow | tail -n 1', timeout=6)
    shd = so2.read().decode('utf-8', 'replace').strip()
    if i % 3 == 0:
        print('   /home/.shadow:\n' + shd, flush=True)
