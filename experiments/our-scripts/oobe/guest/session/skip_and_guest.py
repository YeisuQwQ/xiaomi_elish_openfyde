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

r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'try { window.OobeAPI.skipToLoginForTesting(); "ok"; } catch(e) { String(e); }', 'returnByValue': True})
print('skipToLoginForTesting:', r, flush=True)
time.sleep(5)

# Reconnect to current page (might have navigated)
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
print('targets now:', [(x.get('type'), x.get('url')) for x in targets if x.get('type') in ('page', 'other')], flush=True)
for t in targets:
    if t.get('type') == 'page':
        try:
            w2 = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
            sname = m.cdp_call(w2, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True})
            print('Current screen now:', sname, flush=True)
            rg = m.cdp_call(w2, 2, 'Runtime.evaluate', {'expression': 'try { window.OobeAPI.loginAsGuest(); "invoked"; } catch(e) { String(e); }', 'returnByValue': True})
            print('loginAsGuest:', rg, flush=True)
            w2.close()
        except Exception as e:
            print('conn err (page reloaded ok):', e, flush=True)
        break
