import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def find_oobe_target():
    targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=3).read())
    return next((x for x in targets if x.get('type') == 'page'), None)


def call(js, timeout_s=12):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            t = find_oobe_target()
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
        time.sleep(1.5)
    return 'TIMEOUT'


for attempt in range(4):
    info = call('JSON.stringify({url: location.href, hasApi: !!window.OobeAPI, screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : null})', timeout_s=8)
    print(f'Attempt {attempt} current:', info, flush=True)
    # schedule action in 200ms via setTimeout so evaluate returns before page unload
    action = '''
    (function() {
      if (window.OobeAPI) {
        setTimeout(function() { try { window.OobeAPI.loginAsGuest(); } catch(e) {} }, 300);
        return "scheduled loginAsGuest";
      }
      // Otherwise click guest browse button on login screen or any primary continue button
      const all = Array.from(document.querySelectorAll('*'));
      return "no api at " + location.href;
    })()
    '''
    print('action:', call(action, timeout_s=8), flush=True)
    time.sleep(10)
    after = call('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-api")', timeout_s=8)
    print('after 10s:', after, flush=True)
    if 'oobe' not in str(after).lower():
        print('LEFT OOBE -> SESSION DESKTOP!', flush=True)
        break
