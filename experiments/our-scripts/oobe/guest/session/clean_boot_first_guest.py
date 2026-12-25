import paramiko
import subprocess
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

# Wait for ui to stabilize on OOBE
for i in range(12):
    time.sleep(5)
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
        _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; initctl status ui; initctl status cryptohomed; mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null; cat /sys/kernel/debug/dri/0/state | grep "allocated by" | head -n 2; curl -s --max-time 2 http://127.0.0.1:9229/json | grep "oobe" | head -n 1', timeout=12)
        out = so.read().decode('utf-8', 'replace')
        c.close()
        print(f'[{i}] {out.strip()}', flush=True)
        if 'ui start/running' in out and 'oobe' in out and 'cryptohomed start/running' in out:
            break
    except Exception as e:
        print(f'[{i}] wait ssh: {e}', flush=True)

# Establish clean CDP forward
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19308'], creationflags=0x08000000)
time.sleep(4)
PORT = 19308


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
        time.sleep(1.5)
    return 'ERR'


print('Screen after clean boot:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)

# Navigate cleanly to guest-tos:
# 1) If on connect -> click Get started; if on network-selection -> click NetworkScreen.nextButton (requires network connected; WiFi 1804-5G is already connected!)
cur = ev('window.OobeAPI.getCurrentScreenName()')
if cur == 'connect':
    ev('''(function(){
      function fb(r, d) { if(d>20) return null; for(const e of r.querySelectorAll('*')){ if(e.shadowRoot){const x=fb(e.shadowRoot,d+1); if(x) return x;} if(e.tagName==='CR-BUTTON' && (e.innerText||'').trim()==='Get started'){const rc=e.getBoundingClientRect(); if(rc.width>40) return e;}} return null; }
      const b = fb(document, 0); if (b) b.click();
    })()''')
    time.sleep(5)
print('After Get started:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

cur = ev('window.OobeAPI.getCurrentScreenName()')
if cur == 'network-selection':
    ev('try { window.OobeAPI.screens.NetworkScreen.nextButton.click(); } catch(e){}')
    time.sleep(5)
print('After Network next:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

cur = ev('window.OobeAPI.getCurrentScreenName()')
if cur != 'guest-tos':
    # Try clicking any visible 'browse as Guest' link or button on screen
    ev('''(function(){
      let g=null;
      (function w(r,d){ if(d>20||g) return; for(const e of r.querySelectorAll('*')){ if(e.shadowRoot) w(e.shadowRoot,d+1); const t=(e.innerText||'').trim().toLowerCase(); if((t==='browse as guest' || t.includes('访客')) && e.getBoundingClientRect().width>10){ g=e; } } })(document,0);
      if (g) g.click();
    })()''')
    time.sleep(5)
print('Before accept:', ev('window.OobeAPI.getCurrentScreenName()'), flush=True)

ev('try { window.OobeAPI.screens.GuestTosScreen.nextButton.click(); } catch(e){}')
for i in range(14):
    time.sleep(5)
    u = ev('location.href + " | " + (window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-oobe")')
    print(f'[{i}] {u}', flush=True)

    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=6, look_for_keys=False, allow_agent=False)
        _, so, _ = cc.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; grep -E "cryptohomed:" /tmp/cryptohomed_stderr.log 2>/dev/null | tail -n 2; grep -iE "PrepareGuestVault|SessionStarted|StartSession|logged in|LoginScreen" /var/log/ui/ui.LATEST 2>/dev/null | tail -n 3', timeout=12)
        st = so.read().decode('utf-8', 'replace').strip()
        cc.close()
        print('   state:\n', st[-400:] if st else '(none)', flush=True)
    except Exception as e:
        print('   check err:', e, flush=True)

    if 'chrome://oobe' not in str(u) and u != 'ERR':
        print('🎉 SUCCESS: LEFT OOBE INTO GUEST DESKTOP!', flush=True)
        break
