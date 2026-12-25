import socket, struct, base64, hashlib, json, urllib.request, os, sys, time


def ws_call(url, method, params=None, id_num=1):
    # parse ws://127.0.0.1:9229/devtools/page/...
    rest = url.replace('ws://', '')
    hostport, path = rest.split('/', 1)
    path = '/' + path
    host, port = hostport.split(':')
    s = socket.create_connection((host, int(port)), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    s.sendall(req.encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        buf += s.recv(4096)
    payload = json.dumps({'id': id_num, 'method': method, 'params': params or {}}).encode()

    # client masked frame
    header = bytearray([0x81])
    l = len(payload)
    mask_bit = 0x80
    if l < 126:
        header.append(mask_bit | l)
    elif l < 65536:
        header.append(mask_bit | 126)
        header.extend(struct.pack('>H', l))
    else:
        header.append(mask_bit | 127)
        header.extend(struct.pack('>Q', l))
    mask = os.urandom(4)
    header.extend(mask)
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    s.sendall(bytes(header) + masked)

    # read one frame (handle 126/127 lengths and fragmentation not expected for small results)
    while True:
        h = s.recv(2)
        while len(h) < 2:
            h += s.recv(2 - len(h))
        fin = h[0] & 0x80
        opcode = h[0] & 0x0f
        n = h[1] & 0x7f
        if n == 126:
            ext = s.recv(2)
            while len(ext) < 2: ext += s.recv(2 - len(ext))
            n = struct.unpack('>H', ext)[0]
        elif n == 127:
            ext = s.recv(8)
            while len(ext) < 8: ext += s.recv(8 - len(ext))
            n = struct.unpack('>Q', ext)[0]
        body = b''
        while len(body) < n:
            b = s.recv(n - len(body))
            if not b: break
            body += b
        s.close()
        if opcode == 1:
            return json.loads(body.decode('utf-8', 'replace'))


def ev(expr):
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=5).read())
    t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
    r = ws_call(t['webSocketDebuggerUrl'], 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value')


try:
    cur = ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href')
    print('LOCAL CDP current screen:', cur, flush=True)

    # Click Get started via native OobeAPI or click real button
    if cur == 'connect':
        r1 = ev('window.OobeAPI.screens.WelcomeScreen.nextButton.click(); "ok"')
        print('Welcome next:', r1, flush=True)
        time.sleep(5)
    print('Screen now:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

    # Navigate directly to guest-tos screen via advanceToScreen('guest-tos')! Does OobeAPI have guest-tos key? Check screens keys!
    keys = ev('Object.keys(window.OobeAPI.screens).join(",")')
    print('OobeAPI.screens keys:', keys, flush=True)
except Exception as e:
    print('ERR:', type(e).__name__, str(e), flush=True)
