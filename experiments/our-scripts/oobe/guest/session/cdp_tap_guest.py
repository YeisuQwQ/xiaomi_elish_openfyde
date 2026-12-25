import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))

# Re-find exact center dynamically before tapping
js = '''(function(){
  function findEl(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findEl(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const el = findEl(document, 0);
  if (!el) return JSON.stringify({err: 'not found'});
  el.scrollIntoView();
  const r = el.getBoundingClientRect();
  return JSON.stringify({x: r.x + r.width/2, y: r.y + r.height/2, w: r.width, h: r.height});
})()'''
pos = json.loads(m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})['result']['result']['value'])
print('Target link rect:', pos, flush=True)
x, y = pos['x'], pos['y']

for i, (typ, pts) in enumerate([
    ('touchStart', [{'x': x, 'y': y, 'radiusX': 5, 'radiusY': 5, 'force': 1.0, 'id': 1}]),
    ('touchEnd', [])
]):
    r = m.cdp_call(ws, 10 + i, 'Input.dispatchTouchEvent', {'type': typ, 'touchPoints': pts})
    print(typ, '->', r.get('error'), flush=True)
    time.sleep(0.1)

# Also send mouse click as fallback
m.cdp_call(ws, 20, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
m.cdp_call(ws, 21, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})

time.sleep(12)
try:
    r = m.cdp_call(ws, 30, 'Runtime.evaluate', {'expression': 'location.href + " | " + document.title + " | " + (document.body ? document.body.innerText.slice(0, 120) : "")', 'returnByValue': True})
    print('After tap page:', r, flush=True)
except Exception as e:
    print('WebSocket closed -> page navigated away! (success signal)', e, flush=True)
ws.close()
