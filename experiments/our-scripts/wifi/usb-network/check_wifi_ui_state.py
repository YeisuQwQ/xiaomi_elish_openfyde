import paramiko
import json
import urllib.request
import sys
import subprocess

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

def run(cmd, t=15):
    _, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; ' + cmd, timeout=t)
    return so.read().decode('utf-8', 'replace')

print('=== net.log WiFi status ===')
print(run("grep -iE 'WiFi AP list|wlan0.*registered|UpdateFromEndpoints|ScanDone|presence' /var/log/net.log 2>/dev/null | tail -n 12"))
print('=== touch match in ui.LATEST ===')
print(run("grep -E 'Matched|Received device|Modeset|Test-modeset' /var/log/ui/ui.LATEST 2>/dev/null | head -n 12"))
print('=== usb0 IP ===')
print(run('ip -4 addr show usb0 | grep inet'))
c.close()

# Set up clean local forward to 9229 on port 19290
subprocess.run(['powershell', '-NoProfile', '-Command',
    "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Where-Object { $_.CommandLine -like '*ssh_local_fwd.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"], capture_output=True)
import time
time.sleep(1)
subprocess.Popen(['python', r'E:\AI2\tmp\ssh_local_fwd.py', '19290'], creationflags=0x08000000)
time.sleep(4)

try:
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:19290/json', timeout=6).read())
    print('pages:', [(x.get('type'), x.get('url')) for x in ts if x.get('type') in ('page', 'other')])
    t = next((x for x in ts if x.get('type') == 'page'), None)
    if t:
        ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', ':19290'))
        r = m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True})
        print('Current OOBE screen:', r.get('result', {}).get('result', {}).get('value'))
        ws.close()
except Exception as e:
    print('CDP err:', e)
