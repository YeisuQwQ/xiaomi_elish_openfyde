import json
import sys
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
t = next(x for x in targets if x.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))

js = r'''(function(){
  function walk(root, depth, out) {
    if (depth > 6 || out.length > 120) return;
    const els = root.querySelectorAll('*');
    for (const el of els) {
      const tag = el.tagName.toLowerCase();
      const id = el.id ? '#'+el.id : '';
      if (tag.includes('button') || tag.includes('link') || tag.includes('text') || el.getAttribute('role')==='button' || id) {
        const txt = (el.innerText || el.textContent || '').trim().replace(/\s+/g,' ').slice(0, 80);
        if (txt || id) out.push(tag + id + ' => ' + txt);
      }
      if (el.shadowRoot) walk(el.shadowRoot, depth+1, out);
    }
  }
  const out = [];
  walk(document, 0, out);
  return out.slice(0, 80).join('\n');
})()'''
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
print(r.get('result', {}).get('result', {}).get('value', json.dumps(r)[:500]))
ws.close()
