import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19292


def run_js(js):
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
    t = next(z for z in ts if z.get('type') == 'page')
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
    ws.close()
    return r.get('result', {}).get('result', {}).get('value')


# Find and click visible "Get started" button (or send touch at its coordinates)
pos = run_js(r'''(function(){
  function findBtn(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) { const r = findBtn(el.shadowRoot, d+1); if (r) return r; }
      const txt = (el.innerText || el.textContent || '').trim();
      if (el.tagName === 'CR-BUTTON' && txt === 'Get started') {
        const r = el.getBoundingClientRect();
        const st = getComputedStyle(el);
        if (r.width > 40 && st.display !== 'none' && st.visibility !== 'hidden') return {x: r.x+r.width/2, y: r.y+r.height/2};
      }
    }
    return null;
  }
  return findBtn(document, 0);
})()''')
print('Get started position:', pos, flush=True)

ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
if pos:
    x, y = pos['x'], pos['y']
    m.cdp_call(ws, 1, 'Input.dispatchMouseEvent', {'type': 'mouseMoved', 'x': x, 'y': y})
    m.cdp_call(ws, 2, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'buttons': 1, 'clickCount': 1})
    time.sleep(0.08)
    m.cdp_call(ws, 3, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'buttons': 0, 'clickCount': 1})
ws.close()

time.sleep(6)
ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': r'''(function(){
  const out = [];
  function walk(root, d) {
    if (d > 20) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const r = el.getBoundingClientRect();
      if (r.width < 10 || r.height < 8) continue;
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const txt = (el.children.length === 0 ? (el.innerText || el.textContent || '').trim() : '');
      if (txt && txt.length < 60) out.push(txt);
    }
  }
  walk(document, 0);
  return JSON.stringify({screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href, texts: out.slice(0, 50)});
})()''', 'returnByValue': True})
print('NOW SCREEN:', json.dumps(json.loads(r['result']['result']['value']), ensure_ascii=False, indent=2), flush=True)
ws.close()
