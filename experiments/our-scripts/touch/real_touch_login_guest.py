import paramiko, time

# 1. Compile a tiny static C touch-injector that writes Linux input_event MT touch tap to any /dev/input/eventX
c_src = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <linux/input.h>

static void emit(int fd, unsigned short type, unsigned short code, int val) {
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type; ev.code = code; ev.value = val;
    if (write(fd, &ev, sizeof(ev)) < 0) {}
}

int main(int argc, char **argv) {
    if (argc < 4) { fprintf(stderr, "usage: tap <dev> <x> <y>\n"); return 1; }
    int fd = open(argv[1], O_WRONLY);
    if (fd < 0) { perror("open"); return 1; }
    int x = atoi(argv[2]), y = atoi(argv[3]);
    emit(fd, EV_ABS, ABS_X, x);
    emit(fd, EV_ABS, ABS_Y, y);
    emit(fd, EV_ABS, ABS_MT_POSITION_X, x);
    emit(fd, EV_ABS, ABS_MT_POSITION_Y, y);
    emit(fd, EV_ABS, ABS_MT_TRACKING_ID, 100);
    emit(fd, EV_KEY, BTN_TOUCH, 1);
    emit(fd, EV_SYN, SYN_REPORT, 0);
    usleep(60000);
    emit(fd, EV_ABS, ABS_MT_TRACKING_ID, -1);
    emit(fd, EV_KEY, BTN_TOUCH, 0);
    emit(fd, EV_SYN, SYN_REPORT, 0);
    close(fd);
    return 0;
}
'''
import subprocess
open(r'E:\AI2\tmp\k_tap.c', 'w').write(c_src)
subprocess.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/k_tap.c', '-o', '/mnt/e/AI2/tmp/k_tap_bin'], check=True)

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=10, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\k_tap_bin', '/tmp/k_tap')
sftp.chmod('/tmp/k_tap', 0o755)

# Also upload a simple CDP helper that uses urllib only + writes box coords to file (socket timeout 3s, never hangs)
cdp_src = open(r'E:\AI2\tmp\cdp_screenshot.py', 'r', encoding='utf-8').read()
idx = cdp_src.find('if __name__')
if idx > 0: cdp_src = cdp_src[:idx]
cdp_src = cdp_src.replace('timeout=10', 'timeout=3')
with sftp.file('/tmp/find_coords.py', 'w') as f:
    f.write(cdp_src + "\n" + r'''import sys, json, urllib.request
text = sys.argv[1]
ts = json.loads(urllib.request.urlopen('http://127.0.0.1:9229/json', timeout=3).read())
t = next(z for z in ts if z.get('type') == 'page' and 'oobe' in z.get('url', ''))
ws = ws_connect(t['webSocketDebuggerUrl'])
ws.settimeout(3)
r = cdp_call(ws, 1, 'Runtime.evaluate', {'expression': r"""
(function(targetTxt){
  function findIn(root, d) {
    if (d>20) return null;
    for (const el of root.querySelectorAll('*')) {
      if (el.shadowRoot) { const f = findIn(el.shadowRoot, d+1); if (f) return f; }
      const txt = (el.innerText || el.textContent || '').trim();
      if (txt && txt.toLowerCase().includes(targetTxt.toLowerCase())) {
        const rc = el.getBoundingClientRect();
        // Match clickable small element (button/link, not huge body wrapper)
        if (rc.width > 40 && rc.width < 800 && rc.height > 15 && rc.height < 120) {
          const st = getComputedStyle(el);
          if (st.display !== 'none' && st.visibility !== 'hidden' && rc.bottom > 0) {
            return { x: Math.round(rc.left + rc.width/2), y: Math.round(rc.top + rc.height/2), txt: txt.slice(0, 25), w: Math.round(rc.width), h: Math.round(rc.height) };
          }
        }
      }
    }
    return null;
  }
  const r = findIn(document, 0);
  return r ? JSON.stringify(r) : JSON.stringify({screen: (window.OobeAPI?window.OobeAPI.getCurrentScreenName():location.href), url: location.href});
})("""" + sys.argv[1].replace('"', '') + """")
""", 'returnByValue': True})
ws.close()
val = r.get('result', {}).get('result', {}).get('value', '{}')
open('/tmp/coords.json', 'w').write(str(val))
''')
sftp.close()

def find_btn(txt):
    cmd = f'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 8 python3 /tmp/find_coords.py "{txt}"; cat /tmp/coords.json 2>/dev/null'
    _, so, _ = c.exec_command(cmd, timeout=12)
    out = so.read().decode('utf-8', 'replace').strip()
    print(f'find "{txt}" -> {out}', flush=True)
    import json as _j
    try:
        last_json = _j.loads(out.splitlines()[-1])
        return last_json.get('x'), last_json.get('y')
    except Exception:
        return None, None


def tap(x, y):
    # Find ElisTouchScreen event node on tablet (virtual bridge uinput node)
    cmd = f'''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
DEV=""
for e in /sys/class/input/event*; do
  if grep -q "^ElisTouchScreen" "$e/device/name" 2>/dev/null; then DEV=/dev/input/$(basename $e); break; fi
done
echo "tapping $DEV at {x},{y}"
timeout 3 /tmp/k_tap "$DEV" {x} {y}
'''
    _, so, _ = c.exec_command(cmd, timeout=6)
    print(so.read().decode().strip(), flush=True)


# Also check screen resolution & Chrome window size from JS (logical vs physical scaling!)
cmd = 'export PATH=/usr/bin:/bin:/usr/sbin:/sbin; echo 2047 > /sys/class/backlight/ktz8866-backlight/brightness; cat /sys/class/graphics/fb0/virtual_size 2>/dev/null; modetest -p 2>/dev/null | head -n 5 || true'
_, so, _ = c.exec_command(cmd, timeout=6)
print('fb info:', so.read().decode(), flush=True)

# Tap 1: Get started
x, y = find_btn('Get started')
if x:
    tap(x, y)
time.sleep(5)

# Now on network-selection screen: check buttons on screen, or go to offline flow by clicking Next? Next disabled.
# Use OOBE test API or click via real touch: On network-selection without WiFi, there is NO guest link directly; we can navigate via CDP `window.OobeAPI` if defined or via chrome.send('advanceToScreen', ...)? Check OobeAPI defined right now!
_, so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; timeout 8 python3 -c "import sys; sys.path.insert(0,\'/tmp\'); import urllib.request,json; print(json.loads(urllib.request.urlopen(\'http://127.0.0.1:9229/json\',timeout=3).read())[1][\'url\'])"', timeout=12)
print('page url:', so.read().decode(), flush=True)
c.close()
