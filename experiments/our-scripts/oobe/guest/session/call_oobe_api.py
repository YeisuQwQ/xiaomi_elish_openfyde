import json
import sys
import time
import urllib.request

sys.path.insert(0, r'E:\AI2\tmp')
import cdp_screenshot as m

port = int(sys.argv[1])
targets = json.loads(urllib.request.urlopen(f'http://127.0.0.1:{port}/json', timeout=10).read())
t = next(x for x in targets if x.get('url', '').startswith('chrome://oobe'))
ws = m.ws_connect(t['webSocketDebuggerUrl'].replace(':9229', f':{port}'))

js_proto = r'''(function(){
  const props = new Set();
  let o = window.OobeAPI;
  while (o && o !== Object.prototype) { Object.getOwnPropertyNames(o).forEach(k=>props.add(k)); o = Object.getPrototypeOf(o); }
  return JSON.stringify(Array.from(props).sort());
})()'''
print('OobeAPI methods:', m.cdp_call(ws, 1, 'Runtime.evaluate', {'expression': js_proto, 'returnByValue': True})['result']['result']['value'], flush=True)
ws.close()
