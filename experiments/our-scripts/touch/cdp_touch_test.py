import json
import sys
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
t = next(x for x in targets if x.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
# Listen for touch events on window
js_add = "window.__touchLog=[]; window.addEventListener('touchstart', e=>window.__touchLog.push('start:'+e.touches[0].clientX+','+e.touches[0].clientY), true); window.addEventListener('pointerdown', e=>window.__touchLog.push('pdown:'+e.pointerType+':'+e.clientX+','+e.clientY), true); 'added'"
print(m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js_add, 'returnByValue': True}))

# Inject touch via Input.dispatchTouchEvent at center (300, 480)
for typ in ('touchStart', 'touchEnd'):
    p = {'type': typ, 'touchPoints': [{'x': 300, 'y': 480}]} if typ == 'touchStart' else {'type': typ, 'touchPoints': []}
    print(typ, m.cdp_call(ws, 2, 'Input.dispatchTouchEvent', p).get('error'))

import time
time.sleep(1)
print('LOG after CDP touch:', m.cdp_call(ws, 3, 'Runtime.evaluate', {'expression': 'JSON.stringify(window.__touchLog)', 'returnByValue': True}))
ws.close()
