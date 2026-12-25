import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def get_ws_and_state():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    t = next((z for z in ts if z.get('type') == 'page'), None)
    if not t:
        return None, 'NO_PAGE'
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True})
    return ws, r.get('result', {}).get('result', {}).get('value')


ws, s = get_ws_and_state()
print('Current screen:', s, flush=True)

# If we are on error screen, tap the guest link rect via OobeAPI screens or coordinates
js_tap = r'''(function(){
  function findLink(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findLink(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const link = findLink(document, 0);
  if (link) {
    link.click();
    const r = link.getBoundingClientRect();
    return JSON.stringify({action: 'link.click()', x: r.x+r.width/2, y: r.y+r.height/2});
  }
  // if on guest-tos, click acceptButton visible
  const api = window.OobeAPI;
  if (api && api.getCurrentScreenName && api.getCurrentScreenName() === 'guest-tos') {
    if (api.screens && api.screens.GuestTosScreen) {
      try { api.screens.GuestTosScreen.clickNext(); return 'called GuestTosScreen.clickNext'; } catch(e) { return String(e); }
    }
  }
  return 'no action target';
})()'''
print('Tap action:', m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': js_tap, 'returnByValue': True}), flush=True)
try:
    ws.close()
except Exception:
    pass

for i in range(12):
    time.sleep(4)
    try:
        ws, s = get_ws_and_state()
        print(f'[{i}] screen: {s}', flush=True)
        try:
            ws.close()
        except Exception:
            pass
        if s and s not in ('error-message', 'guest-tos', 'NO_PAGE', 'chrome://oobe/oobe'):
            print('SUCCESSFULLY MOVED BEYOND OOBE TO DESKTOP SESSION!', flush=True)
            break
        if s == 'guest-tos':
            ws, _ = get_ws_and_state()
            if ws:
                m.cdp_call(ws, 3, 'Runtime.evaluate', {'expression': 'try { window.OobeAPI.screens.GuestTosScreen.clickNext(); } catch(e){}', 'returnByValue': True})
                ws.close()
    except Exception as e:
        print(f'[{i}] re-connecting (session starting)...', e, flush=True)
