import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def page_ws():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    t = next((z for z in ts if z.get('type') == 'page'), None)
    return t, (m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}')) if t else None)


def get_state():
    for _ in range(5):
        try:
            t, ws = page_ws()
            if not ws:
                time.sleep(1)
                continue
            r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True})
            ws.close()
            return r.get('result', {}).get('result', {}).get('value')
        except Exception:
            time.sleep(1)
    return 'unknown'


def tap_elem_by_pred(pred_js):
    t, ws = page_ws()
    if not ws:
        return 'no ws'
    try:
        js = f'''(function(){{
          function findEl(root, d) {{
            if (d > 20) return null;
            for (const el of root.querySelectorAll('*')) {{
              if (el.shadowRoot) {{ const r = findEl(el.shadowRoot, d+1); if (r) return r; }}
              if ({pred_js}) return el;
            }}
            return null;
          }}
          const el = findEl(document, 0);
          if (!el) return null;
          const r = el.getBoundingClientRect();
          return {{x: r.x + r.width/2, y: r.y + r.height/2, txt: (el.innerText || el.textContent || '').slice(0, 40)}};
        }})()'''
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
        pos = r.get('result', {}).get('result', {}).get('value')
        if pos and 'x' in pos:
            x, y = pos['x'], pos['y']
            m.cdp_call(ws, 2, 'Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
            time.sleep(0.06)
            m.cdp_call(ws, 3, 'Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            m.cdp_call(ws, 4, 'Input.dispatchMouseEvent', {'type': 'mousePressed', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
            m.cdp_call(ws, 5, 'Input.dispatchMouseEvent', {'type': 'mouseReleased', 'x': x, 'y': y, 'button': 'left', 'clickCount': 1})
            ws.close()
            return 'tapped ' + str(pos)
        ws.close()
        return 'not found'
    except Exception as e:
        try:
            ws.close()
        except Exception:
            pass
        return f'err {e}'


print('Step A: current screen =', get_state())
if get_state() != 'guest-tos':
    print('Clicking browse as Guest link...')
    print(tap_elem_by_pred("el.id === 'error-guest-signin-link'"))
    for _ in range(10):
        time.sleep(2)
        s = get_state()
        print('  state:', s)
        if s == 'guest-tos':
            break

print('Now on guest-tos. Listing interactive elements:')
t, ws = page_ws()
if ws:
    js = r'''(function(){
      const out = [];
      function walk(root, d) {
        if (d > 20) return;
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) walk(el.shadowRoot, d+1);
          const r = el.getBoundingClientRect();
          if (r.width < 5 || r.height < 5) continue;
          const tag = (el.tagName || '').toLowerCase();
          if (tag.includes('check') || tag.includes('button') || el.getAttribute('role') === 'checkbox' || el.getAttribute('role') === 'button' || el.id) {
            out.push({tag, id: el.id, txt: (el.innerText || el.textContent || '').trim().slice(0, 40), checked: el.checked, dis: el.disabled, x: Math.round(r.x+r.width/2), y: Math.round(r.y+r.height/2)});
          }
        }
      }
      walk(document, 0);
      return JSON.stringify(out.slice(0, 30));
    })()'''
    print(m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})['result']['result']['value'])
    ws.close()

print('Tapping any visible checkbox / tos checkbox...')
print(tap_elem_by_pred("el.id && (el.id.toLowerCase().includes('check') || el.id.toLowerCase().includes('tos') || el.id.toLowerCase().includes('agree')) || (el.tagName && el.tagName.toLowerCase().includes('checkbox'))"))
time.sleep(2)
print('Tapping continue / next / accept button...')
print(tap_elem_by_pred("(el.tagName === 'CR-BUTTON' || el.tagName === 'OOBE-TEXT-BUTTON') && !el.disabled && /next|continue|accept|start|ok|i agree/i.test((el.innerText || el.textContent || '').trim())"))

for i in range(8):
    time.sleep(5)
    s = get_state()
    print(f'After accept [{i}]: {s}', flush=True)
    if s and s not in ('guest-tos', 'unknown', 'chrome://oobe/oobe'):
        print('ADVANCED PAST GUEST TOS!', flush=True)
