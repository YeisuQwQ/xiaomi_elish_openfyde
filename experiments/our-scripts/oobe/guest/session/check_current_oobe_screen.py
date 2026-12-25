import paramiko, json, sys, threading, socketserver, select, time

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

srv = S(('127.0.0.1', 19388), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19388/json', timeout=5).read())
for z in ts:
    if z.get('type') == 'page':
        print('PAGE:', z.get('id'), z.get('url'), flush=True)

t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19388'))
ws.settimeout(5)
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': '''(function(){
  const out = {screen: (window.OobeAPI?window.OobeAPI.getCurrentScreenName():'no-api'), texts: []};
  (function w(root, d){ if(d>15) return; for(const el of root.querySelectorAll('*')){ if(el.shadowRoot) w(el.shadowRoot,d+1); const rc=el.getBoundingClientRect(); if(rc.width<25||rc.height<12) continue; if(el.tagName==='CR-BUTTON'||el.tagName==='A'||el.tagName==='BUTTON'||el.tagName==='H1'||el.tagName==='OFC-HEADING'){ const t=(el.innerText||'').trim(); if(t && t.length<80) out.texts.push(el.tagName+':'+t); } } })(document,0);
  return out;
})()''', 'returnByValue': True})
print('Current page details:', json.dumps(r.get('result', {}).get('result', {}).get('value'), ensure_ascii=False), flush=True)
ws.close()

# Also check session_manager log for any recent login attempts:
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; tail -n 80 /var/log/ui/ui.LATEST | grep -v "camera_hal_delegate" | tail -n 30', timeout=10)
print('Recent non-camera UI logs:\n' + so.read().decode('utf-8', 'replace'))
c.close()
