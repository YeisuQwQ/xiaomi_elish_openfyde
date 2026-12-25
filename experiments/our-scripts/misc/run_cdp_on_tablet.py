import json, socket, base64, struct, urllib.request, time

def ws_call(ws_url, expr, cid=1):
    p = ws_url.replace('ws://', '').split('/', 1)
    hostport = p[0]; path = '/' + p[1]
    host, port = hostport.split(':')
    s = socket.create_connection((host, int(port)), timeout=6)
    key = base64.b64encode(b'0123456789abcdef').decode()
    req = f'GET {path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
    s.sendall(req.encode())
    buf = b''
    while b'\r\n\r\n' not in buf:
        c = s.recv(1024)
        if not c: raise EOFError()
        buf += c
    payload = json.dumps({'id': cid, 'method': 'Runtime.evaluate', 'params': {'expression': expr, 'returnByValue': True}}).encode()
    hdr = bytearray([0x81])
    n = len(payload)
    if n < 126: hdr.append(0x80 | n)
    elif n < 65536: hdr.extend([0x80|126, (n>>8)&255, n&255])
    mask = b'\x12\x34\x56\x78'
    hdr.extend(mask)
    s.sendall(bytes(hdr) + bytes(b ^ mask[i%4] for i, b in enumerate(payload)))
    def rbytes(k):
        o = b''
        while len(o) < k:
            c = s.recv(k - len(o))
            if not c: raise EOFError()
            o += c
        return o
    while True:
        h = rbytes(2)
        ln = h[1] & 127
        if ln == 126: ln = struct.unpack('>H', rbytes(2))[0]
        elif ln == 127: ln = struct.unpack('>Q', rbytes(8))[0]
        body = rbytes(ln)
        try:
            j = json.loads(body.decode('utf-8', 'replace'))
            if j.get('id') == cid:
                s.close()
                return j.get('result', {}).get('result', {}).get('value', j)
        except Exception:
            continue

def page_ws():
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=5).read())
    t = next(x for x in ts if x.get('type') == 'page')
    return t['webSocketDebuggerUrl'], t['url']

ws, u = page_ws()
print('URL:', u, 'Screen:', ws_call(ws, 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-api"'), flush=True)

# Step 1: advanceToScreen('error-message') to get the official 'browse as Guest' link that is wired to the full guest flow!
print('Advance to error-message:', ws_call(ws, '(function(){ try { window.OobeAPI.advanceToScreen("error-message"); return "ok"; } catch(e) { return String(e); } })()'), flush=True)
time.sleep(5)
ws, u = page_ws()
print('Now screen:', ws_call(ws, 'window.OobeAPI.getCurrentScreenName()'), flush=True)

# Step 2: click the #error-guest-signin-link element inside shadow DOM (now visible on error screen so click handler fires)
js_link = r'''(function(){
  function findLink(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findLink(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = findLink(document, 0);
  if (l) { l.click(); return 'clicked visible browse as Guest'; }
  return 'link not found';
})()'''
print('Click guest link:', ws_call(ws, js_link), flush=True)
time.sleep(5)
ws, u = page_ws()
print('Screen after guest link:', ws_call(ws, 'window.OobeAPI.getCurrentScreenName()'), flush=True)

# Step 3: click the REAL visible accept button inside guest-tos-element's shadow DOM (find element by matching inner text AND offsetParent !== null AND rect width>50 AND y>600)
js_acc = r'''(function(){
  let target = null;
  function walk(root, d) {
    if (d > 20 || target) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const tag = el.tagName || '';
      if (tag === 'CR-BUTTON' || tag === 'BUTTON' || tag === 'OOBE-NEXT-BUTTON') {
        const r = el.getBoundingClientRect();
        const st = getComputedStyle(el);
        if (r.width > 50 && r.width < 350 && r.y > 500 && r.y < 950 && st.display !== 'none' && st.visibility !== 'hidden' && parseFloat(st.opacity || '1') > 0.5) {
          const txt = (el.innerText || el.textContent || '').trim();
          if (txt.includes('Accept') || txt.includes('Next') || txt.includes('acceptButton') || el.id === 'acceptButton') target = el;
        }
      }
    }
  }
  walk(document, 0);
  if (target) {
    target.click();
    // Also if cr-button wraps inner native button, click that too
    if (target.shadowRoot) { const ib = target.shadowRoot.querySelector('button'); if (ib) ib.click(); }
    return 'clicked visible accept: ' + (target.innerText || target.textContent).trim() + ' rectY=' + Math.round(target.getBoundingClientRect().y);
  }
  return 'no visible accept found';
})()'''
print('Click accept:', ws_call(ws, js_acc), flush=True)

for i in range(8):
    time.sleep(4)
    try:
        ws, u = page_ws()
        sc = ws_call(ws, '(location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe"))', timeout_s=4) if False else ws_call(ws, 'location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
        print(f'[{i}] {sc}', flush=True)
        if 'chrome://oobe' not in str(sc):
            print('SUCCESS: Entered non-OOBE desktop session!', flush=True)
            break
    except Exception as e:
        print(f'[{i}] page reloaded/switching ({e})', flush=True)
