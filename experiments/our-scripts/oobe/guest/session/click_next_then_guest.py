import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19298


def ev(js):
    for _ in range(6):
        try:
            ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=4).read())
            t = next((z for z in ts if z.get('type') == 'page'), None)
            if not t:
                time.sleep(1)
                continue
            ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
            try:
                r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
                ws.close()
                return r.get('result', {}).get('result', {}).get('value')
            except Exception:
                try:
                    ws.close()
                except Exception:
                    pass
        except Exception:
            pass
        time.sleep(1)
    return 'ERR'


# Click Next button on network-selection (via OobeAPI screens.NetworkScreen.nextButton.click())
print('Click NetworkScreen nextButton:', ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); "ok" } catch(e) { String(e) }'), flush=True)
time.sleep(8)
print('Screen after Next:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Find guest link/button on current screen
guest_info = ev(r'''(function(){
  const out = [];
  function w(root, d) {
    if (d > 20) return;
    for (const e of root.querySelectorAll('*')) {
      if (e.shadowRoot) w(e.shadowRoot, d+1);
      const r = e.getBoundingClientRect();
      if (r.width < 15 || r.height < 8) continue;
      const st = getComputedStyle(e);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const t = (e.innerText || e.textContent || '').trim().slice(0, 50);
      if (t && (t.toLowerCase().includes('guest') || t.includes('访客') || e.tagName === 'CR-BUTTON' || e.tagName === 'A')) {
        out.push(e.tagName + '#' + e.id + ' "' + t + '" @(' + Math.round(r.x+r.width/2) + ',' + Math.round(r.y+r.height/2) + ')');
      }
    }
  }
  w(document, 0);
  return out.slice(0, 20).join(' | ');
})()''')
print('Screen elements:', guest_info, flush=True)
