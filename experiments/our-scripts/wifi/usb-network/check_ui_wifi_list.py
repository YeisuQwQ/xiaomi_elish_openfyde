import json
import sys
import time
import urllib.request
import subprocess

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Ensure clean port forward on 19292
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19292'], creationflags=0x08000000)
time.sleep(4)

PORT = 19292
ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
print('Pages:', [(x.get('type'), x.get('url')) for x in ts if x.get('type') in ('page', 'other')], flush=True)
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))

js = r'''(function(){
  const out = [];
  function walk(root, d) {
    if (d > 20) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const r = el.getBoundingClientRect();
      if (r.width < 10 || r.height < 8) continue;
      const st = getComputedStyle(el);
      if (st.display === 'none' || st.visibility === 'hidden') continue;
      const txt = (el.children.length === 0 ? (el.innerText || el.textContent || '').trim() : '');
      if (txt && txt.length < 60) out.push(txt);
    }
  }
  walk(document, 0);
  return JSON.stringify({
    screen: window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href,
    texts: out.slice(0, 60)
  });
})()'''
r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js, 'returnByValue': True})
print('SCREEN CONTENT:', json.dumps(json.loads(r['result']['result']['value']), ensure_ascii=False, indent=2), flush=True)
ws.close()
