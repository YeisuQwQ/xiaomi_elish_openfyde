import http.server
import socketserver
import sys
import threading
import time
import urllib.request
from pathlib import Path

GZ_DIR = Path('/home/yeisu/chromaos-port/platform2-build-r150/stateful-lab/ram-rootfs-build-263cfb44')
SERVE_FILE = GZ_DIR/'ram-fydeos-gpt.raw.gz'
BIND_IP = '10.77.0.22'
PORT = 8000
OUT_DIR = Path('/mnt/e/AI2/tmp/elish-r150-cable/ramos-live')
OUT_DIR.mkdir(parents=True, exist_ok=True)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/ram-fydeos-gpt.raw.gz':
            self.send_response(404)
            self.end_headers()
            return
        sz = SERVE_FILE.stat().st_size
        self.send_response(200)
        self.send_header('Content-Type', 'application/gzip')
        self.send_header('Content-Length', str(sz))
        self.end_headers()
        sent = 0
        t0 = time.time()
        with SERVE_FILE.open('rb') as f:
            while True:
                b = f.read(4*1024*1024)
                if not b:
                    break
                self.wfile.write(b)
                sent += len(b)
        dt = time.time() - t0
        print(f'SERVED {sent} bytes in {dt:.1f}s ({sent/1e6/max(dt,0.1):.1f} MB/s)', flush=True)

    def log_message(self, fmt, *args):
        print('HTTPLOG', fmt % args, flush=True)


class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def poll_logs(stop_event):
    end = time.time() + 300
    n = 0
    while time.time() < end and not stop_event.is_set():
        time.sleep(8)
        try:
            with urllib.request.urlopen('http://10.77.0.1:8081/', timeout=3) as r:
                data = r.read()
            (OUT_DIR/f'live-logs-{n:03d}.txt').write_bytes(data)
            (OUT_DIR/'live-logs-latest.txt').write_bytes(data)
            print(f'POLLED live logs {len(data)} bytes (#{n})', flush=True)
            n += 1
        except Exception as e:
            pass


def main():
    stop = threading.Event()
    t = threading.Thread(target=poll_logs, args=(stop,), daemon=True)
    t.start()
    srv = ThreadingServer((BIND_IP, PORT), Handler)
    print(f'Serving {SERVE_FILE} ({SERVE_FILE.stat().st_size} bytes) on http://{BIND_IP}:{PORT}/ram-fydeos-gpt.raw.gz', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()


if __name__ == '__main__':
    main()
