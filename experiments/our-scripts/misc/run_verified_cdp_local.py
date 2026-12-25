import paramiko

# Read verified ws_connect & cdp_call from local cdp_screenshot.py and upload the module to tablet
cdp_mod_src = open(r'E:\AI2\tmp\cdp_screenshot.py', 'r', encoding='utf-8').read()
# Strip any top-level execution code after `if __name__` so importing is safe
idx = cdp_mod_src.find('if __name__')
if idx > 0:
    cdp_mod_src = cdp_mod_src[:idx]

runner = cdp_mod_src + r"""


import urllib.request, json, time

def ev(expr):
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=5).read())
    t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
    ws = ws_connect(t['webSocketDebuggerUrl'])
    try:
        r = cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r.get('result', {}).get('result', {}).get('value')
    finally:
        ws.close()

cur = ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href')
print('Screen:', cur, flush=True)

# Show guest link directly: navigate to error-message then click error-guest-signin-link then GuestTos accept
# Actually can we go directly to guest-tos screen via advanceToScreen? Check keys of screens
keys = ev('Object.keys(window.OobeAPI.screens || {}).join(",")')
print('Screens:', keys, flush=True)

# Try GuestTosScreen directly if present, otherwise go via error-guest-signin-link
if 'GuestTosScreen' in str(keys):
    print('Advancing to guest-tos via OobeAPI...', flush=True)
    print('advanceToScreen(guest-tos):', ev('try { window.OobeAPI.advanceToScreen("guest-tos"); "ok" } catch(e){ String(e) }'), flush=True)
    time.sleep(4)
    print('Now screen:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
    print('Accept:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "ok" } catch(e){ String(e) }'), flush=True)
else:
    ev('try { window.OobeAPI.advanceToScreen("error-message"); } catch(e){}')
    time.sleep(4)
    print('On error-message, screen=', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
    ev('''(function(){
      function fl(root, d) { if(d>20) return null; for(const el of root.querySelectorAll('*')){ if(el.id==='error-guest-signin-link') return el; if(el.shadowRoot){const r=fl(el.shadowRoot,d+1); if(r) return r;} } return null; }
      const l = fl(document,0); if(l) l.click();
    })()''')
    time.sleep(4)
    print('Screen before accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)
    print('Accept:', ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); "ok" } catch(e){ String(e) }'), flush=True)

for i in range(12):
    time.sleep(5)
    try:
        u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
        print(f'[{i}] {u}', flush=True)
    except Exception as e:
        print(f'[{i}] ev err: {type(e).__name__}', flush=True)
    import subprocess
    m = subprocess.run(['sh', '-c', 'mount | grep -E "chronos|dm-" | head -n 8; grep -E "PrepareGuestVault|UserLoggedIn|SessionStarted|error_id=" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 4'], capture_output=True, text=True).stdout
    if m.strip():
        print('    state: ' + m.strip().replace('\n', ' | ')[:500], flush=True)
    if i > 0:
        try:
            u2 = ev('location.href')
            if 'chrome://oobe' not in str(u2):
                print('ENTERED DESKTOP SESSION URL=' + str(u2), flush=True)
                break
        except Exception:
            pass
"""

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
with sftp.file('/tmp/cdp_run_guest.py', 'w') as f:
    f.write(runner)
sftp.close()

_, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 110 python3 -u /tmp/cdp_run_guest.py', timeout=120)
print(so.read().decode('utf-8', 'replace'))
err = se.read().decode('utf-8', 'replace')
if err:
    print('STDERR:', err[:500])
c.close()
