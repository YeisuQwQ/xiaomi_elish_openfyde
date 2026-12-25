import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', port=22, username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)

def run(cmd, t=35):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

# Step 1: Ensure WiFi wlan0 has MAC and wpasupplicant sees it (without killing shill if we can avoid it)
cmd1 = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
ip link set dev wlan0 address 02:11:22:33:44:55 2>/dev/null || true
ip link set wlan0 up 2>/dev/null || true

# Check touch match in latest ui logs
echo "=== TOUCH MATCH ==="
grep -h "touch_device_manager" /var/log/ui/ui.* 2>/dev/null | tail -n 6
initctl status elish-ts-bridge

# Check WiFi services in shill via Service/Devices introspection on root node using ls or python dbus? Use dbus-send on known interfaces:
# Let's check what properties exist on / via introspect
dbus-send --system --print-reply --dest=org.chromium.flimflam / org.freedesktop.DBus.Introspectable.Introspect 2>&1 | head -n 40

# Query wpasupplicant directly via its interface path /fi/w1/wpa_supplicant1/Interfaces/wlan0
dbus-send --system --print-reply --dest=fi.w1.wpa_supplicant1 /fi/w1/wpa_supplicant1 org.freedesktop.DBus.ObjectManager.GetManagedObjects 2>&1 | head -n 30
'''
o, e = run(cmd1)
print('STEP 1:\n', o)

# Also start CDP tunnel via paramiko direct-tcpip for clean control (no extra ssh.exe tunnel needed)
import json, urllib.request, sys
sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m
import socket, base64, struct

# Write a tiny CDP client that speaks over paramiko direct-tcpip channel directly to 127.0.0.1:9229!
class SockWrap:
    def __init__(self, chan):
        self.chan = chan
    def sendall(self, b):
        self.chan.sendall(b)
    def recv(self, n):
        return self.chan.recv(n)
    def close(self):
        self.chan.close()

chan = c.get_transport().open_channel('direct-tcpip', ('127.0.0.1', 9229), ('127.0.0.1', 12345))
# m.ws_connect expects socket object; use a helper that creates socket from channel? m.ws_connect calls socket.create_connection.
# Instead use HTTP to get targets via channel and do simple websocket handshake ourselves or use m with monkeypatched socket.create_connection!
import socket as orig_socket
real_create_conn = orig_socket.create_connection
def patched_create_conn(addr, *a, **kw):
    ch = c.get_transport().open_channel('direct-tcpip', ('127.0.0.1', addr[1]), ('127.0.0.1', 12346))
    w = SockWrap(ch)
    class FakeSock(w):
        pass
    return FakeSock()
orig_socket.create_connection = patched_create_conn
import urllib.request as ur
real_urlopen = ur.urlopen
def patched_urlopen(req, *a, **kw):
    url = req if isinstance(req, str) else req.full_url
    port = int(url.split(':')[2].split('/')[0])
    ch = c.get_transport().open_channel('direct-tcpip', ('127.0.0.1', port), ('127.0.0.1', 12347))
    ch.sendall(f'GET /json HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n'.encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        b2 = ch.recv(4096)
        if not b2: break
        buf += b2
    body = buf.split(b'\r\n\r\n', 1)[1]
    class Resp:
        def read(self): return body
    return Resp()
ur.urlopen = patched_urlopen

try:
    ts = json.loads(ur.urlopen('http://127.0.0.1:9229/json').read())
    print('OPEN PAGES:', [(t.get('type'), t.get('url')) for t in ts if t.get('type') in ('page', 'other')], flush=True)
    t = next((x for x in ts if x.get('type') == 'page'), None)
    if t:
        ws = m.ws_connect(t['webSocketDebuggerUrl'])
        js = r'''(function(){
          return JSON.stringify({
            screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href,
            guestLink: !!document.querySelector('a') || true
          });
        })()'''
        print('OOBE STATE:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True}), flush=True)
        ws.close()
except Exception as ex:
    print('CDP error:', ex, flush=True)

c.close()
