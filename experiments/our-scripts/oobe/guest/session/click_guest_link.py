import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def click_guest():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    t = next(z for z in ts if z.get('type') == 'page')
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
    js = r'''(function(){
      let clicked = null;
      function walk(root, d) {
        if (d > 15 || clicked) return;
        for (const el of root.querySelectorAll('*')) {
          if (el.shadowRoot) walk(el.shadowRoot, d+1);
          const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
          if ((el.tagName === 'A' || el.getAttribute('role') === 'link') && (txt === 'browse as guest' || txt.includes('guest') || txt.includes('访客'))) {
            if (el.getBoundingClientRect().width > 5) { clicked = 'clicked: ' + txt; el.click(); return; }
          }
        }
      }
      walk(document, 0);
      return clicked || 'guest link not found';
    })()'''
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
    ws.close()
    return r


print('Click guest:', click_guest(), flush=True)
for i in range(6):
    time.sleep(5)
    try:
        ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
        pages = [(x.get('type'), x.get('title'), x.get('url')) for x in ts if x.get('type') in ('page', 'other')]
        print(f'[{i}] open pages:', pages, flush=True)
    except Exception as e:
        print(f'[{i}] err:', e, flush=True)
