import json
import sys
import time
import urllib.request
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19280


def page_target():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=5).read())
    return next((z for z in ts if z.get('type') == 'page'), None)


def eval_js(js):
    for _ in range(6):
        try:
            t = page_target()
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
                ws.close()
                return r.get('result', {}).get('result', {}).get('value', r)
            except Exception:
                try:
                    ws.close()
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(1.5)
    return 'ERR'


print('Current page:', eval_js('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-api")'), flush=True)

# List ALL interactive elements visible right now with exact rects
vis = eval_js(r'''(function(){
  const items = [];
  function walk(root, d) {
    if (d > 20) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const r = el.getBoundingClientRect();
      if (r.width < 10 || r.height < 8 || r.x < -100) continue;
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const tag = (el.tagName || '').toLowerCase();
      if (tag.includes('button') || tag === 'a' || tag === 'cr-link' || tag.includes('checkbox') || el.getAttribute('role') === 'button' || el.getAttribute('role') === 'link') {
        items.push({tag, id: el.id, txt: (el.innerText || el.textContent || '').trim().slice(0, 40), dis: el.disabled || el.getAttribute('disabled') !== null, x: Math.round(r.x+r.width/2), y: Math.round(r.y+r.height/2)});
      }
    }
  }
  walk(document, 0);
  return JSON.stringify(items.slice(0, 20));
})()''')
print('Visible interactive items:', vis, flush=True)
