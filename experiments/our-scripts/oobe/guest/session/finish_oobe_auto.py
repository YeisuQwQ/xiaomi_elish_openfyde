import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def eval_on_oobe(js_expr, timeout_s=20):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=3).read())
            t = next((x for x in targets if x.get('url', '').startswith('chrome://oobe')), None)
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js_expr, 'returnByValue': True})
                ws.close()
                return r.get('result', {}).get('result', {}).get('value', r)
            except Exception:
                try:
                    ws.close()
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(1.5)
    return 'TIMEOUT'


print('Step 1: check current OOBE screen and list visible screens', flush=True)
print(eval_on_oobe('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "none"'), flush=True)

print('Step 2: try skipToLoginForTesting and wait 10s', flush=True)
try:
    print(eval_on_oobe('window.OobeAPI.skipToLoginForTesting(); "done"', timeout_s=5), flush=True)
except Exception as e:
    print('expected disconnect', e, flush=True)
time.sleep(12)

print('Screen after skip:', eval_on_oobe('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "not oobe page (session started?)"', timeout_s=15), flush=True)
