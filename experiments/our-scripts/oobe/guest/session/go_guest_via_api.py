import json
import sys
import time
import urllib.request
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19312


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


# Try skipPostLoginScreens / skipToLoginForTesting in sequence
print('skipToLoginForTesting:', ev('(function(){ try { window.OobeAPI.skipToLoginForTesting(); return "ok"; } catch(e){ return String(e); } })()'), flush=True)
time.sleep(8)
print('Screen now:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

# Also list guest links/buttons on the new screen
info = ev(r'''(function(){
  const out = [];
  (function w(r, d){ if(d>20) return; for(const e of r.querySelectorAll('*')){ if(e.shadowRoot) w(e.shadowRoot,d+1); const rc=e.getBoundingClientRect(); if(rc.width<15||rc.height<8) continue; const st=getComputedStyle(e); if(st.display==='none') continue; const t=(e.innerText||e.textContent||'').trim(); if(t && (t.toLowerCase().includes('guest') || t.includes('访客'))) out.push(e.tagName + '#' + e.id + ' "' + t.slice(0,30) + '"'); } })(document,0);
  return out.join(' | ');
})()''')
print('Guest elements:', info, flush=True)
