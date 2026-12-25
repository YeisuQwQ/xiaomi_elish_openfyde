import json
import sys
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Connect via paramiko local port forward in background (already running on 19280? check)
for p in (19280, 19281):
    try:
        ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{p}/json', timeout=3).read())
        print('Found forward on', p)
        break
    except Exception:
        ts = None

if not ts:
    import subprocess as s
    s.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19281'], creationflags=0x08000000)
    import time
    time.sleep(4)
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19281/json', timeout=5).read())
    p = 19281

t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{p}'))

js = r'''(function(){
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
      if (txt && txt.length < 60) out.push(el.tagName + ': ' + txt);
    }
  }
  walk(document, 0);
  return JSON.stringify({
    screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href,
    texts: out.slice(0, 60)
  });
})()'''
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
print(json.dumps(json.loads(r['result']['result']['value']), ensure_ascii=False, indent=2))
ws.close()
