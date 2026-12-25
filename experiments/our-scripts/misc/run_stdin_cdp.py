import paramiko

cdp_src = open(r'E:\AI2\tmp\cdp_screenshot.py', 'r', encoding='utf-8').read()
idx = cdp_src.find('if __name__')
if idx > 0:
    cdp_src = cdp_src[:idx]

script = cdp_src + "\n" + r'''
import urllib.request, json, time

def ev(expr):
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=4).read())
    t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
    ws = ws_connect(t['webSocketDebuggerUrl'])
    try:
        r = cdp_call(ws, 1, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True})
        return r.get('result', {}).get('result', {}).get('value')
    finally:
        ws.close()

print('Step1 current screen:', ev('window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href'), flush=True)
keys = ev('Object.keys(window.OobeAPI.screens || {}).join(",")')
print('Screens:', keys, flush=True)
'''


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

stdin, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 20 python3 -', timeout=25)
stdin.write(script)
stdin.channel.shutdown_write()
print(so.read().decode('utf-8', 'replace'), flush=True)
err = se.read().decode('utf-8', 'replace')
if err:
    print('ERR:', err[:800], flush=True)
c.close()
