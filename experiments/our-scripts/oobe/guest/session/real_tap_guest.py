import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def conn():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    t = next(z for z in ts if z.get('type') == 'page')
    return m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))


ws = conn()
# Get screen + exact bounding rect of the guest <a> element
js = r'''(function(){
  let found = null;
  function walk(root, d) {
    if (d > 15 || found) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
      if ((el.tagName === 'A' || el.getAttribute('role') === 'link' || el.tagName === 'CR-LINK') && txt.includes('guest')) {
        const r = el.getBoundingClientRect();
        if (r.width > 5) { found = {txt, x: r.x + r.width/2, y: r.y + r.height/2}; return; }
      }
    }
  }
  walk(document, 0);
  const api = window.OobeAPI;
  return JSON.stringify({screen: api ? api.getCurrentScreenName() : '?', guest: found});
})()'''
info = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})['result']['result']['value']
print('Info:', info, flush=True)
obj = json.loads(info)

if obj.get('guest'):
    x, y = obj['guest']['x'], obj['guest']['y']
    # Use real pointer/mouse + touch sequence at exact coordinates on guest element directly
    js_tap = r'''(function(){
      let targetEl = null;
      function walk(root, d) {
        if (d > 15 || targetEl) return;
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) walk(el.shadowRoot, d+1);
          const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
          if ((el.tagName === 'A' || el.tagName === 'CR-LINK') && txt.includes('guest')) { targetEl = el; return; }
        }
      }
      walk(document, 0);
      if (!targetEl) return 'no el';
      const r = targetEl.getBoundingClientRect();
      const opts = {bubbles: true, cancelable: true, composed: true, view: window, clientX: r.x + r.width/2, clientY: r.y + r.height/2, button: 0};
      targetEl.dispatchEvent(new MouseEvent('mousedown', opts));
      targetEl.dispatchEvent(new MouseEvent('mouseup', opts));
      targetEl.dispatchEvent(new MouseEvent('click', opts));
      targetEl.dispatchEvent(new PointerEvent('pointerup', Object.assign({}, opts, {pointerType:'touch'})));
      targetEl.dispatchEvent(new Event('tap', {bubbles: true, composed: true}));
      return 'dispatched full click/tap sequence';
    })()'''
    print('Tap result:', m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': js_tap, 'returnByValue': True}), flush=True)

# Also use OobeAPI directly via screens.GaiaScreen (if available) to trigger its login flow
js_api = r'''(function(){
  try {
    const api = window.OobeAPI;
    if (!api) return 'no api';
    // call loginAsGuest via the internal Oobe instance
    if (window.Oobe && window.Oobe.loginAsGuest) { window.Oobe.loginAsGuest(); return 'Oobe.loginAsGuest called'; }
    if (typeof api.loginAsGuest === 'function') { api.loginAsGuest(); return 'api.loginAsGuest called'; }
    return 'methods: ' + Object.getOwnPropertyNames(Object.getPrototypeOf(api)).join(',');
  } catch(e) { return 'err: ' + e; }
})()'''
print('API call:', m.cdp_call(ws, 3, 'Runtime.evaluate', {'expression': js_api, 'returnByValue': True}), flush=True)
time.sleep(6)
try:
    r2 = m.cdp_call(ws, 4, 'Runtime.evaluate', {'expression': 'location.href', 'returnByValue': True})
    print('URL after:', r2, flush=True)
except Exception as e:
    print('ws closed (navigation/restart happening):', e, flush=True)
ws.close()
