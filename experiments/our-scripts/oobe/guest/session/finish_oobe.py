import json
import sys
import urllib.request
import time

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
print('Available targets:', [(t.get('type'), t.get('title'), t.get('url')[:60]) for t in targets], flush=True)

# Check touch bridge status via window check not here; first find OOBE page
t = next((x for x in targets if x.get('url', '').startswith('chrome://oobe')), None)
if t:
    ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
    js_list = "Object.keys(window).filter(k => /oobe|Oobe|test|Test|wizard|Wizard|autotest/i.test(k)).join(', ')"
    print('OOBE globals:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js_list, 'returnByValue': True}), flush=True)
    # Try chrome.autotestPrivate / chrome.oobe / oobe API surface
    js_probe = r'''(function(){
      const r = {};
      if (window.oobe) r['oobe'] = Object.keys(window.oobe);
      if (chrome.oobe) r['chrome.oobe'] = Object.keys(chrome.oobe).slice(0, 30);
      if (chrome.autotestPrivate) r['autotestPrivate'] = Object.keys(chrome.autotestPrivate).filter(k=>/oobe|login|session|wizard|user|complete|skip/i.test(k));
      return JSON.stringify(r);
    })()'''
    print('OOBE API probe:', m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': js_probe, 'returnByValue': True}), flush=True)
    ws.close()
