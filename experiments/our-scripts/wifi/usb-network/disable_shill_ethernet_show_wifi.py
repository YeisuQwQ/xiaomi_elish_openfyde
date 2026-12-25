import paramiko, time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

cmd = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Use D-Bus to call org.chromium.flimflam.Manager.DisableTechnology("ethernet") (or SetProperty DisabledTechnologies array ["ethernet"])
timeout 5 dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.DisableTechnology string:ethernet 2>&1
sleep 3
# Also ensure WiFi technology is enabled in shill:
timeout 5 dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.EnableTechnology string:wifi 2>&1
sleep 4
# Verify usb0 still UP with IP and ssh reachable (we are connected via it right now so it IS alive!)
ip addr show usb0 | head -n 4
echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness
'''
_, so, _ = c.exec_command(cmd, timeout=18)
print(so.read().decode('utf-8', 'replace'), flush=True)
time.sleep(3)
c.close()

# Now read OOBE network page visible text via paramiko forward
c2 = paramiko.SSHClient()
c2.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c2.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
transport = c2.get_transport()
import socketserver, select, threading, json, sys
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
srv = S(('127.0.0.1', 19377), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)
sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m, urllib.request
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19377/json', timeout=4).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19377'))
ws.settimeout(5)
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': r'''(function(){
  const texts = [];
  (function w(root, d){ if(d>20) return; for(const el of root.querySelectorAll('*')){ if(el.shadowRoot) w(el.shadowRoot,d+1); if(el.children.length===0){ const t=(el.innerText||'').trim(); const rc=el.getBoundingClientRect(); if(t && rc.width>20 && t.length<45 && rc.bottom>0 && rc.top<1500) texts.push(t); } } })(document,0);
  return Array.from(new Set(texts)).slice(0, 40);
})()''', 'returnByValue': True})
print('Screen visible text now:', json.dumps(r.get('result', {}).get('result', {}).get('value'), ensure_ascii=False), flush=True)
ws.close()
c2.close()
