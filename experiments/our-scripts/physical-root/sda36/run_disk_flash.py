import paramiko
import subprocess
import time
import os
import shutil
import http.server
import socketserver
import threading
from pathlib import Path

fb = r'platform-tools\fastboot.exe'

# 1. Copy rootfs.ext4 to E: drive so Windows HTTP server can stream it fast
src_wsl = r'\\wsl.localhost\Debian\home\yeisu\disk-build-elish\rootfs.ext4'
dst_e = Path(r'E:\AI2\tmp\elish-r150-cable\disk-install\rootfs.raw')
print('Copying rootfs.ext4 from WSL to E: drive for streaming...', flush=True)
t0 = time.time()
shutil.copyfile(src_wsl, dst_e)
print(f'Copied {dst_e.stat().st_size} bytes in {time.time()-t0:.1f}s', flush=True)

# 2. Start HTTP server on port 8002 serving rootfs.raw
done_event = threading.Event()

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(dst_e.parent), **kw)

class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

httpd = S(('0.0.0.0', 8002), H)
threading.Thread(target=httpd.serve_forever, daemon=True).start()

# 3. Notify server on port 8003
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

# 4. Reboot current RAM device to Fastboot via SSH reboot helper
print('Sending current RAM tablet to Fastboot...', flush=True)
try:
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
    sftp = c.open_sftp()
    sftp.put(r'E:\AI2\tmp\reboot_to_fb_bin', '/tmp/reboot_fb_x')
    sftp.chmod('/tmp/reboot_fb_x', 0o755)
    sftp.close()
    try:
        c.exec_command('/tmp/reboot_fb_x', timeout=5)
    except Exception:
        pass
    c.close()
except Exception as e:
    print('SSH reboot err (may already be in fastboot):', e, flush=True)

back = False
for i in range(30):
    time.sleep(2)
    o = subprocess.run([fb, 'devices', '-l'], capture_output=True, text=True).stdout
    if 'fastboot' in o:
        print(f'In Fastboot after {(i+1)*2}s', flush=True)
        back = True
        break
if not back:
    raise SystemExit('Tablet did not enter Fastboot!')

subprocess.run([fb, '-s', 'YOUR_SERIAL', 'boot', r'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-flasher-TEMP-ONLY.img'], check=True, timeout=60)
print('Flasher kernel booted. Waiting for write completion callback...', flush=True)

# Monitor HTTP server log via flag or done_event
start = time.time()
while time.time() - start < 300:
    if done_event.wait(timeout=5):
        print(f'DEVICE REPORTED FLASH_FINISHED_OK after {time.time()-start:.1f}s!', flush=True)
        break
    print(f'  ... waiting ({int(time.time()-start)}s elapsed)', flush=True)
else:
    print('Timed out waiting for completion callback!', flush=True)
