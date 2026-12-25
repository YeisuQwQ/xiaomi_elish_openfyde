import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def get_page_target():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    return next((x for x in ts if x.get('type') == 'page'), None)


def run_js(js):
    for _ in range(5):
        try:
            t = get_page_target()
            if not t:
                time.sleep(1.5)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
            r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
            ws.close()
            return r.get('result', {}).get('result', {}).get('value', r)
        except Exception:
            time.sleep(1.5)
    return 'ERR'


print('URL + screen:', run_js('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")'))

# List visible primary/secondary text buttons on screen
btns = run_js(r'''(function(){
  const out = [];
  function walk(root, d) {
    if (d > 10) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const tag = el.tagName ? el.tagName.toLowerCase() : '';
      if (tag.includes('button') || el.getAttribute('role') === 'button' || tag === 'a') {
        const r = el.getBoundingClientRect();
        if (r.width > 30 && r.height > 20) {
          const txt = (el.innerText || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 60);
          if (txt && !out.some(x => x.txt === txt && Math.abs(x.x - (r.x+r.width/2)) < 5))
            out.push({txt, id: el.id, x: Math.round(r.x + r.width/2), y: Math.round(r.y + r.height/2)});
        }
      }
    }
  }
  walk(document, 0);
  return JSON.stringify(out);
})()''')
print('Buttons on screen:', btns)
