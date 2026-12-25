import paramiko

# Upload verified ws_connect/cdp_call to tablet and run a short non-blocking script with socket timeouts so it NEVER hangs!
cdp_src = open(r'E:\AI2\tmp\cdp_screenshot.py', 'r', encoding='utf-8').read()
idx = cdp_src.find('if __name__')
if idx > 0:
    cdp_src = cdp_src[:idx]
# Ensure every socket timeout is 3 seconds so it never blocks >3s
cdp_src = cdp_src.replace('timeout=10', 'timeout=3')

script = cdp_src + r"""
import urllib.request, json, time

def ev(expr):
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=3).read())
    t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
    ws = ws_connect(t['webSocketDebuggerUrl'])
    ws.settimeout(3)
    try:
        r = cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r.get('result', {}).get('result', {}).get('value')
    finally:
        ws.close()

cur = ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href')
print('Current screen:', cur, flush=True)
keys = ev('Object.keys(window.OobeAPI ? window.OobeAPI.screens : {}).join(",")')
print('Screens:', keys, flush=True)

# Navigate: if connect click welcome next
if cur == 'connect':
    ev('try { window.OobeAPI.screens.WelcomeScreen.nextButton.click(); "ok" } catch(e){ String(e) }')
    time.sleep(3)
cur = ev('window.OobeAPI.getCurrentScreenName()')
print('After welcome:', cur, flush=True)

# Go to error-message via advanceToScreen then click error-guest-signin-link
ev('try { window.OobeAPI.advanceToScreen("error-message"); "ok" } catch(e) { String(e) }')
time.sleep(3)
cur = ev('window.OobeAPI.getCurrentScreenName()')
print('After advanceToScreen(error-message):', cur, flush=True)

if cur != 'error-message':
    # Try clicking NetworkScreen next or skip? Check visible guest text on current screen:
    print('Looking for guest links on current screen...', flush=True)
    has_guest = ev('''(function(){
      function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link' || (el.innerText && /guest/i.test(el.innerText) && el.getBoundingClientRect().width>30)) return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
      const l = fl(document,0); if(l){ l.click(); return "clicked:" + (l.id || l.innerText.slice(0,30)); } return "none";
    })()''')
    print('Guest link click:', has_guest, flush=True)
else:
    r = ev('''(function(){
      function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
      const l = fl(document,0); if(l){ l.click(); return "clicked"; } return "notfound";
    })()''')
    print('error-guest-signin-link click:', r, flush=True)

time.sleep(3)
print('Screen before GuestTos accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
print('Accept click:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "clicked" } catch(e) { String(e) }'), flush=True)

for i in range(10):
    time.sleep(3)
    try:
        u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
        print(f'[{i}] {u}', flush=True)
        if 'chrome://oobe' not in str(u):
            print('SUCCESS ENTERED DESKTOP!', flush=True)
            break
    except Exception as e:
        print(f'[{i}] page check exc: {type(e).__name__}', flush=True)
"""

# Save to file on tablet via SFTP and run in background thread with timeout so we read output cleanly
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/guest_run.py', 'w') as f:
    f.write(script)
sftp.close()

# Run synchronously via exec_command with generous timeout (script takes at most ~45s due to 3s socket timeouts)
_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 90 python3 -u /tmp/guest_run.py', timeout=100)
print(so.read().decode('utf-8', 'replace'), flush=True)
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:800], flush=True)
c.close()
