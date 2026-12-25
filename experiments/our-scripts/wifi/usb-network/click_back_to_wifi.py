import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19296


def run_js(js):
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
    t = next(z for z in ts if z.get('type') == 'page')
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
    ws.close()
    return r.get('result', {}).get('result', {}).get('value')


res = run_js(r'''(function(){
  let back = null;
  function walk(root, d) {
    if (d > 20 || back) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      if ((el.innerText || '').trim() === 'Back' || (el.innerText || '').trim() === '返回') {
        if (el.tagName === 'CR-BUTTON' || el.tagName === 'DIV') {
          const r = el.getBoundingClientRect();
          if (r.width > 15 && r.width < 120 && r.y < 150) back = el;
        }
      }
    }
  }
  walk(document, 0);
  if (back) { back.click(); return 'clicked Back (' + back.tagName + ')'; }
  return 'back not found';
})()''')
print('Back action:', res, flush=True)
time.sleep(5)

info = run_js(r'''(function(){
  const hit = document.elementFromPoint(300, 250);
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
      if (txt && txt.length < 50) out.push(txt);
    }
  }
  walk(document, 0);
  return JSON.stringify({hitAt250: hit ? hit.tagName + '.' + hit.className : null, texts: out.slice(0, 30)});
})()''')
print('NOW:', json.dumps(json.loads(info), ensure_ascii=False), flush=True)
