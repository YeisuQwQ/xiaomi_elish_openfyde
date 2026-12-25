import base64
import hashlib
import json
import os
import socket
import struct
import sys
import urllib.request


def ws_connect(url):
    # ws://127.0.0.1:PORT/devtools/page/ID
    rest = url[len('ws://'):]
    hostport, path = rest.split('/', 1)
    path = '/' + path
    host, port = hostport.split(':')
    port = int(port)
    s = socket.create_connection((host, port), timeout=10)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {hostport}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    s.sendall(req.encode())
    resp = b''
    while b'\r\n\r\n' not in resp:
        resp += s.recv(4096)
    if b'101' not in resp.split(b'\r\n')[0]:
        raise RuntimeError(f'WS handshake failed: {resp[:200]}')
    return s


def ws_send(s, data):
    b = data.encode()
    mask = os.urandom(4)
    header = bytearray()
    header.append(0x81)
    n = len(b)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header += struct.pack('>H', n)
    else:
        header.append(0x80 | 127)
        header += struct.pack('>Q', n)
    header += mask
    masked = bytes(b[i] ^ mask[i % 4] for i in range(len(b)))
    s.sendall(bytes(header) + masked)


def _recv_exact(s, n):
    out = b''
    while len(out) < n:
        d = s.recv(n - len(out))
        if not d:
            raise EOFError('ws closed')
        out += d
    return out


def ws_recv(s):
    while True:
        h = _recv_exact(s, 2)
        op = h[0] & 0x0f
        n = h[1] & 0x7f
        if n == 126:
            n = struct.unpack('>H', _recv_exact(s, 2))[0]
        elif n == 127:
            n = struct.unpack('>Q', _recv_exact(s, 8))[0]
        payload = _recv_exact(s, n)
        if op == 0x1:
            return payload.decode('utf-8', 'replace')
        if op == 0x8:
            raise EOFError('ws close frame')


def cdp_call(s, mid, method, params=None):
    ws_send(s, json.dumps({'id': mid, 'method': method, 'params': params or {}}))
    while True:
        msg = json.loads(ws_recv(s))
        if msg.get('id') == mid:
            return msg


def main():
    port = int(sys.argv[1])
    out_png = sys.argv[2]
    targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
    target = None
    for t in targets:
        if t.get('url', '').startswith('chrome://oobe'):
            target = t
            break
    if not target:
        for t in targets:
            if t.get('type') == 'page':
                target = t
                break
    print('Using target:', target.get('id'), target.get('title'), target.get('url'), flush=True)
    ws_url = target['webSocketDebuggerUrl'].replace(':9229', f':{port}')
    s = ws_connect(ws_url)
    r1 = cdp_call(s, 1, 'Page.enable')
    print('Page.enable:', r1.get('error'), flush=True)
    r2 = cdp_call(s, 2, 'Runtime.evaluate', {'expression': 'JSON.stringify({w:innerWidth,h:innerHeight,dpr:devicePixelRatio,ua:navigator.userAgent,title:document.title,bodyLen:document.body?document.body.innerHTML.length:0})', 'returnByValue': True})
    print('Page info:', json.dumps(r2.get('result'), ensure_ascii=False)[:500], flush=True)
    r3 = cdp_call(s, 3, 'Page.captureScreenshot', {'format': 'png'})
    if 'result' in r3 and 'data' in r3['result']:
        data = base64.b64decode(r3['result']['data'])
        open(out_png, 'wb').write(data)
        print(f'Screenshot saved to {out_png} ({len(data)} bytes)', flush=True)
    else:
        print('Screenshot failed:', json.dumps(r3)[:600], flush=True)
    s.close()


if __name__ == '__main__':
    main()
