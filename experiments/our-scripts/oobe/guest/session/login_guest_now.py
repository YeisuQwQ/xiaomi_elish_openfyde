import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
t = next(x for x in targets if x.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))

print('Current OOBE screen:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI.getCurrentScreenName()', 'returnByValue': True}), flush=True)
r = m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': 'window.OobeAPI.loginAsGuest(); "invoked"', 'returnByValue': True, 'awaitPromise': True})
print('loginAsGuest result:', json.dumps(r)[:400], flush=True)
time.sleep(15)
ws.close()
