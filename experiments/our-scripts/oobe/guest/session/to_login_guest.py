import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def eval_page(js, timeout_s=10):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=3).read())
            t = next((x for x in targets if x.get('type') == 'page'), None)
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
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
        time.sleep(1)
    return 'TIMEOUT'


print('1. schedule skipToLoginForTesting:', eval_page('(function(){ setTimeout(function(){ try { window.OobeAPI.skipToLoginForTesting(); } catch(e) { window.__err=String(e); } }, 200); return "scheduled"; })()'))
time.sleep(10)
print('2. after skip, screen info:', eval_page('JSON.stringify({url: location.href, screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : null, err: window.__err || null})'))
