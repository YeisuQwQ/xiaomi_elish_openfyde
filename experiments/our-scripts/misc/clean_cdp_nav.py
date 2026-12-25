import subprocess
import time
import json
import urllib.request
import sys

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
time.sleep(2)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19350'], creationflags=0x08000000)
time.sleep(4)
PORT = 19350

ts = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json', timeout=6).read())
print('Targets:', [(x.get('id'), x.get('type'), x.get('url')) for x in ts if x.get('type') == 'page'], flush=True)
t = next(z for z in ts if z.get('type') == 'page')
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{PORT}'))


def ev(expr):
    r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
    return r.get('result', {}).get('result', {}).get('value', r)


print('screen:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-api"'), flush=True)
# Use advanceToScreen('connect') then skip network via test API skipPostLoginScreens? Actually advanceToScreen('offline-login') or 'user-creation'?
# Better: click Next on network-selection? Next is disabled because WiFi disconnected (shill didn't reconnect wifi).
# Let's skip network screen using OobeAPI.advanceToScreen('error-message') - earlier advanceToScreen('error-message') returned ok!
print('advanceToScreen(error-message):', ev('try { window.OobeAPI.advanceToScreen("error-message"); "ok" } catch(e) { String(e) }'), flush=True)
time.sleep(5)
print('screen now:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : "no-api"'), flush=True)
