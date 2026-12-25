import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])


def page_ws():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=5).read())
    t = next((z for z in ts if z.get('type') == 'page'), None)
    return t, (m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}')) if t else None)


for step in range(10):
    try:
        t, ws = page_ws()
        if not t:
            print('No page target! Desktop session may be starting.', flush=True)
            break
        info = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'location.href + " | screen=" + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "none")', 'returnByValue': True}).get('result', {}).get('result', {}).get('value')
        print(f'[{step}] {info}', flush=True)
        if 'chrome://oobe' not in str(info):
            print('Reaching desktop / non-OOBE session page!', flush=True)
            ws.close()
            break

        # Click any visible checkbox (guest TOS) and then Next/Accept button
        js_act = r'''(function(){
          let clicked = [];
          function walk(root, d) {
            if (d > 15) return;
            for (const el of root.querySelectorAll('*')) {
              if (el.shadowRoot) walk(el.shadowRoot, d+1);
              const tag = (el.tagName || '').toLowerCase();
              if (tag.includes('checkbox') || el.getAttribute('role') === 'checkbox') {
                const r = el.getBoundingClientRect();
                if (r.width > 10 && !el.checked) { el.click(); clicked.push('checkbox'); }
              }
            }
          }
          walk(document, 0);
          // Also call API button click if available (guest TOS accept)
          if (window.OobeAPI && window.OobeAPI.screens && window.OobeAPI.screens.GuestTosScreen) {
            try {
              const s = window.OobeAPI.screens.GuestTosScreen;
              if (s && typeof s.clickNext === 'function') { s.clickNext(); clicked.push('GuestTosScreen.clickNext'); }
            } catch(e) {}
          }
          // Fallback click CR-BUTTON Next/Accept
          const findBtn = function(root, d) {
            if (d > 15) return null;
            for (const el of root.querySelectorAll('*')) {
              if (el.shadowRoot) { const r = findBtn(el.shadowRoot, d+1); if (r) return r; }
              const t = (el.innerText || el.textContent || '').trim().toLowerCase();
              if ((el.tagName === 'CR-BUTTON' || el.tagName === 'OOBE-TEXT-BUTTON') && (t === 'next' || t.includes('accept') || t.includes('continue') || t.includes('get started'))) {
                const r = el.getBoundingClientRect();
                if (r.width > 20 && !el.disabled) return el;
              }
            }
            return null;
          };
          const b = findBtn(document, 0);
          if (b) { b.click(); clicked.push('button:' + (b.innerText || b.textContent).trim()); }
          return clicked.join(', ') || 'no action taken';
        })()'''
        res = m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': js_act, 'returnByValue': True})
        print('   action:', res.get('result', {}).get('result', {}).get('value'), flush=True)
        ws.close()
    except Exception as e:
        print(f'[{step}] exception (reloading/session):', e, flush=True)
    time.sleep(7)
