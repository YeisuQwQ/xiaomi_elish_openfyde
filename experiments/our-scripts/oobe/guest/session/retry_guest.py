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

# Ensure on guest-tos, then click bottom cr-button via DOM .click()
js = r'''(function(){
  function findTextBtn(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) { const r = findTextBtn(el.shadowRoot, d+1); if (r) return r; }
      const r = el.getBoundingClientRect();
      if (el.tagName === 'CR-BUTTON' && r.width > 40 && r.y > 700) {
        const st = getComputedStyle(el);
        if (st.display !== 'none' && st.visibility !== 'hidden') return el;
      }
    }
    return null;
  }
  const b = findTextBtn(document, 0);
  if (b) { setTimeout(() => b.click(), 50); return 'clicked ' + (b.innerText || b.textContent).trim(); }
  // fallback tap guest link
  function findLink(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findLink(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = findLink(document, 0);
  if (l) { l.click(); return 'clicked guest link'; }
  return 'nothing to click';
})()'''
print('Action:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True}), flush=True)
try:
    ws.close()
except Exception:
    pass
