import json
import sys
import time
import urllib.request
import paramiko

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19298


def ev(js):
    for _ in range(5):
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


r = ev('''(function(){
  try {
    window.OobeAPI.screens.GuestTosScreen.nextButton.click();
    return 'GuestTosScreen.nextButton.click() OK';
  } catch(e) {
    // fallback direct click on inner cr-button of guest-tos-element via evaluate (synchronous in page context)
    const gt = document.querySelector('guest-tos-element');
    if (gt && gt.shadowRoot) {
      const b = gt.shadowRoot.querySelector('cr-button#button, oobe-next-button');
      if (b) { b.click(); return 'clicked inner element ' + b.tagName; }
    }
    return 'err: ' + String(e);
  }
})()''')
print('Trigger:', r, flush=True)

for i in range(10):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ls -la /tmp/mounter_hash.txt 2>/dev/null; cat /tmp/mounter_hash.txt 2>/dev/null; tail -n 6 /tmp/mounter_direct_err.log 2>/dev/null; mount | grep -E "chronos/user|cryptohome" | head -n 5; grep -iE "PrepareGuestVault|Login failure|Wizard screen" /var/log/ui/ui.LATEST | tail -n 3', timeout=12)
    st = so.read().decode('utf-8', 'replace').strip()
    c.close()
    print('   status:\n', st or '(none)', flush=True)
    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('ENTERED GUEST DESKTOP!', flush=True)
        break
