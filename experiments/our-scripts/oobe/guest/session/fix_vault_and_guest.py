import paramiko
import time

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(cmd, t=20):
    _, so, se = c.exec_command(cmd, timeout=t)
    return so.read().decode('utf-8', 'replace'), se.read().decode('utf-8', 'replace')

# Step 1: Fix the mnt_chrome regular file -> directory, and create daemon-store dirs & labels
cmd1 = r'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
# Capture mounter stderr if it fails again
if [ -f /usr/sbin/cryptohome-namespace-mounter ] && [ ! -f /usr/sbin/cryptohome-namespace-mounter.real ]; then
  cp /usr/sbin/cryptohome-namespace-mounter /usr/sbin/cryptohome-namespace-mounter.real
  printf '#!/bin/sh\nexec /usr/sbin/cryptohome-namespace-mounter.real "$@" 2>>/tmp/nsm-err.log\n' > /usr/sbin/cryptohome-namespace-mounter
  chmod 755 /usr/sbin/cryptohome-namespace-mounter
fi
rm -f /tmp/nsm-err.log

# If mnt_chrome is a file, unmount any handle and replace with dir
umount -l /run/namespaces/mnt_chrome 2>/dev/null || true
if [ -e /run/namespaces/mnt_chrome ] && [ ! -d /run/namespaces/mnt_chrome ]; then
  rm -f /run/namespaces/mnt_chrome
fi
mkdir -p /run/namespaces/mnt_chrome /run/cryptohome/ephemeral_mount /run/daemon-store /run/daemon-store-cache /var/lib/chronos /home/.shadow /var/lib/chronos/.shadow
chmod 0755 /run/namespaces /run/namespaces/mnt_chrome /run/cryptohome /run/cryptohome/ephemeral_mount /run/daemon-store /run/daemon-store-cache /var/lib/chronos
mount --make-rshared / 2>/dev/null || true
mount --make-rshared /run 2>/dev/null || true
restorecon -RF /run/namespaces /run/cryptohome /var/lib/chronos /run/daemon-store 2>/dev/null || true
ls -ld /run/namespaces /run/namespaces/mnt_chrome /run/cryptohome/ephemeral_mount
'''
o, e = run(cmd1)
print('VAULT DIRS FIX:\n', o)

# Also clean previous leftover guest mounts if any so cryptohomed has clean slate
o, e = run('mount | grep cryptohome || echo "no cryptohome mounts"')
print(o)

# Step 2: Add LD_PRELOAD fallback? Better NOT rely on fallback if native mounter works now!
# Trigger guest login via CDP by going to error-message guest link (or OobeAPI loginAsGuest)
import urllib.request, json, sys
sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

PORT = 19296
ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))

# Use OobeAPI screens to navigate cleanly to guest flow, or click guest link then click guest-tos next via direct DOM click on cr-button at y~819
js_start = r'''(function(){
  const api = window.OobeAPI;
  // Navigate to a state where guest can be started cleanly: call api.advanceToScreen('error-message')? Or directly find guest link or call loginAsGuest?
  // Better: check if screens.UserCreationScreen or GaiaScreen has loginAsGuest or if we can advance to login screen.
  // Actually clicking 'browse as Guest' worked before. Let's find it across whole document (even hidden screens in oobe):
  function findGuest(root, d) {
    if (d > 20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.id === 'error-guest-signin-link') return el;
      if (el.shadowRoot) { const r = findGuest(el.shadowRoot, d+1); if (r) return r; }
    }
    return null;
  }
  const l = findGuest(document, 0);
  if (l) {
    // First make sure error screen is active so handler fires: advanceToScreen('error-message')? No, error-message has specific reason. Use OobeAPI advanceToScreen? Let's check what advanceToScreen('gaia') gives (login page has guest button!)
    return 'found link, current=' + api.getCurrentScreenName();
  }
  return 'no link, current=' + (api ? api.getCurrentScreenName() : '?');
})()'''
print('Page check:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js_start, 'returnByValue': True})['result']['result']['value'], flush=True)

# Navigate to gaia (login screen) via advanceToScreen('gaia'), which has proper login flow handlers!
print('Advance to gaia:', m.cdp_call(ws, 2, 'Runtime.evaluate', {'expression': 'try { window.OobeAPI.advanceToScreen("gaia"); "ok"; } catch(e) { String(e); }', 'returnByValue': True}), flush=True)
time.sleep(4)
try:
    ws.close()
except Exception:
    pass

# Reconnect and inspect screen + click guest login
ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
cur = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI.getCurrentScreenName()', 'returnByValue': True})['result']['result']['value']
print('Screen now:', cur, flush=True)

# On Gaia login screen, find guest button and click via OobeAPI.loginAsGuest() or visible element
js_gaia = r'''(function(){
  const api = window.OobeAPI;
  // Look for guest button or link in Gaia screen
  let g = null;
  function walk(root, d) {
    if (d > 20 || g) return;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) walk(el.shadowRoot, d+1);
      const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
      if ((txt.includes('guest') || txt.includes('访客')) && el.getBoundingClientRect().width > 15 && txt.length < 40) {
        g = el;
      }
    }
  }
  walk(document, 0);
  if (g) { g.click(); return 'clicked element: ' + (g.innerText || g.textContent).trim(); }
  // fallback: loginAsGuest via api
  setTimeout(() => { try { api.loginAsGuest(); } catch(e){} }, 100);
  return 'scheduled api.loginAsGuest';
})()'''
print('Guest click on gaia:', m.cdp_call(ws, 3, 'Runtime.evaluate', {'expression': js_gaia, 'returnByValue': True}), flush=True)
time.sleep(5)

# Handle guest-tos if appears: click the VISIBLE guest-tos accept button (#acceptButton inside guest-tos shadowRoot or visible cr-button at y~819)
def click_guest_accept():
    ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
    t = next(z for z in ts if z.get('type') == 'page')
    w2 = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))
    js_acc = r'''(function(){
      const api = window.OobeAPI;
      const scr = api ? api.getCurrentScreenName() : location.href;
      // Find guest-tos element and click its shadowRoot button
      const gt = document.querySelector('guest-tos-element') || (function(){ let f=null; (function w(r,d){ if(d>15||f) return; for(const e of r.querySelectorAll('*')){ if(e.tagName==='GUEST-TOS-ELEMENT'){f=e;return;} if(e.shadowRoot) w(e.shadowRoot,d+1);} })(document,0); return f; })();
      if (gt && gt.shadowRoot) {
        // Direct click inside guest-tos-element shadow root on oobe-next-button or its inner button
        const next = gt.shadowRoot.querySelector('#acceptButton') || gt.shadowRoot.querySelector('oobe-next-button');
        if (next) {
          next.click();
          const inner = next.shadowRoot ? next.shadowRoot.querySelector('button, cr-button') : null;
          if (inner) inner.click();
          return 'clicked guest-tos inner next button, screen=' + scr;
        }
      }
      // fallback: api.screens.GuestTosScreen.clickNext()
      if (api && api.screens && api.screens.GuestTosScreen) {
        try { api.screens.GuestTosScreen.nextButton.click(); return 'api nextButton.click()'; } catch(e) {}
      }
      return 'no accept target, screen=' + scr;
    })()'''
    r = m.cdp_call(w2, 1, 'Runtime.evaluate', {'expression': js_acc, 'returnByValue': True})
    w2.close()
    return r.get('result', {}).get('result', {}).get('value')

for i in range(6):
    try:
        print(f'Accept step {i}:', click_guest_accept(), flush=True)
    except Exception as e:
        print(f'Accept step {i} exc (navigation?):', e, flush=True)
    time.sleep(5)
    # Check open pages & nsm errors
    o, _ = run('tail -n 4 /tmp/nsm-err.log 2>/dev/null || echo "no nsm errors"; mount | grep -E "cryptohome|home/chronos" | head -n 5; curl -s --max-time 2 http://127.0.0.1:9229/json | grep "\"url\"" | head -n 4')
    print('   state:\n', o, flush=True)

c.close()
