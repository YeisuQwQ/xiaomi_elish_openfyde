import paramiko, json, time, sys, threading, socketserver, select

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)

# 1. Introspect org.chromium.SessionManager D-Bus methods (pure C dbus-send, no browser!)
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 4 dbus-send --system --print-reply --dest=org.chromium.SessionManager /org/chromium/SessionManager org.freedesktop.DBus.Introspectable.Introspect 2>&1', timeout=8)
print('=== SessionManager Introspect ===\n' + so.read().decode('utf-8', 'replace')[:3000], flush=True)

# 2. Pure CDP Input domain mouse clicks (NO Runtime.evaluate calling chrome.send!)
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

srv = S(('127.0.0.1', 19378), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
time.sleep(1)

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import urllib.request

def with_ws():
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19378/json', timeout=4).read())
    t = next(z for z in ts if z.get('type') == 'page' and z.get('url', '').startswith('chrome://oobe'))
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19378'))
    ws.settimeout(6)
    return ws


def click_at(x, y):
    ws = with_ws()
    try:
        m.cdp_call(ws, 1, 'Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})
        time.sleep(0.1)
        m.cdp_call(ws, 2, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'buttons': 1, 'clickCount': 1})
        time.sleep(0.1)
        m.cdp_call(ws, 3, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'buttons': 0, 'clickCount': 1})
        print(f'real mouse click sent at ({x},{y})', flush=True)
    finally:
        ws.close()


def find_text_rect(txt):
    ws = with_ws()
    try:
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': f'''(function(){{
          function findIn(root, d) {{
            if (d>20) return null;
            for (const el of root.querySelectorAll('*')) {{
              if (el.shadowRoot) {{ const f = findIn(el.shadowRoot, d+1); if (f) return f; }}
              const t = (el.innerText || '').trim();
              if (t && t.toLowerCase().includes("{txt.lower()}") && t.length < 60) {{
                const rc = el.getBoundingClientRect();
                if (rc.width > 40 && rc.width < 900 && rc.height > 20 && rc.height < 100 && rc.bottom > 0 && rc.top < window.innerHeight) {{
                  return {{x: rc.left + rc.width/2, y: rc.top + rc.height/2, txt: t.slice(0,40)}};
                }}
              }}
            }}
            return null;
          }}
          const res = findIn(document, 0);
          return res ? JSON.stringify(res) : null;
        }})()''', 'returnByValue': True})
        v = r.get('result', {}).get('result', {}).get('value')
        return json.loads(v) if v else None
    finally:
        ws.close()


# Find clickable elements on current screen and click "Add other WiFi network" or "Next"? Wait: without wifi, how does a real user skip network in ChromeOS OOBE?
# Real user clicks "Next" (disabled until online) OR selects a WiFi!
# Let's check WiFi scan via iw (C tool, no python!) to see if our WiFi scan can see SSIDs directly! If iw sees SSIDs, we can connect via iw + wpa_supplicant manually so shill sees an ONLINE wifi network -> Next turns green automatically!!
_, so2, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ip link set wlan0 up; timeout 8 iw dev wlan0 scan 2>&1 | grep -E "SSID:|signal:" | head -n 20', timeout=15)
print('=== Direct iw scan results ===\n' + so2.read().decode('utf-8', 'replace'), flush=True)
