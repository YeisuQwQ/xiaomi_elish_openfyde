import subprocess
import time
import threading
import http.server
import socketserver
from pathlib import Path

fb = r'platform-tools\fastboot.exe'
dst_e = Path(r'E:\AI2\tmp\elish-r150-cable\disk-install\rootfs.raw')
print('rootfs.raw size:', dst_e.stat().st_size, flush=True)

done_event = threading.Event()

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(dst_e.parent), **kw)
    def log_message(self, fmt, *args):
        print('HTTP:', fmt % args, flush=True)

class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

httpd = S(('0.0.0.0', 8002), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

class HN(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        print('NOTIFY FROM TABLET:', self.path, flush=True)
        if 'done' in self.path:
            done_event.set()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'OK')
    def log_message(self, *args):
        pass

hn = S(('0.0.0.0', 8003), HN)
threading.Thread(target=hn.serve_forever, daemon=True).start()

print('Watching for Fastboot device...', flush=True)
while True:
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o and 'YOUR_SERIAL' in o:
        print('Fastboot detected!', flush=True)
        break
    time.sleep(3)

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-flasher-TEMP-ONLY.img'], check=True, timeout=60)
print('Flasher boot image sent. Streaming 4GB image over USB...', flush=True)

start = time.time()
while time.time() - start < 360:
    if done_event.wait(timeout=5):
        print(f'DEVICE REPORTED FLASH_FINISHED_OK after {time.time()-start:.1f}s!', flush=True)
        break
    print(f'  ... waiting ({int(time.time()-start)}s elapsed)', flush=True)
