import paramiko

cdp_src = open(r'E:\AI2\tmp\cdp_screenshot.py', 'r', encoding='utf-8').read()
idx = cdp_src.find('if __name__')
if idx > 0:
    cdp_src = cdp_src[:idx]

script = cdp_src + "\n" + r'''
import sys, urllib.request, json, time
def log(m):
    sys.stderr.write(str(m) + "\n")
    sys.stderr.flush()

try:
    ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=4).read())
    log('targets count: ' + str(len(ts)))
    t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
    log('ws url: ' + t['webSocketDebuggerUrl'])
    ws = ws_connect(t['webSocketDebuggerUrl'])
    log('ws connected!')
    r = cdp_call(ws, 1, 'Runtime.evaluate', {'expression': 'window.OobeAPI ? window.OobeAPI.getCurrentScreenName() : location.href', 'returnByValue': True})
    log('screen = ' + str(r.get('result', {}).get('result', {}).get('value')))
    keys = cdp_call(ws, 2, 'Runtime.evaluate', {'expression': 'Object.keys(window.OobeAPI.screens || {}).join(",")', 'returnByValue': True})
    log('keys = ' + str(keys.get('result', {}).get('result', {}).get('value')))
    ws.close()
except Exception as e:
    import traceback
    log('EXC: ' + traceback.format_exc())
'''


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

stdin, so, se = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 15 python3 -u -', timeout=22)
stdin.write(script)
stdin.channel.shutdown_write()
out = so.read().decode('utf-8', 'replace')
err = se.read().decode('utf-8', 'replace')
print('STDOUT:', out)
print('STDERR:\n', err)
c.close()
