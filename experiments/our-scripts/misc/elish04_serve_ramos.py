import http.server
import socketserver
import sys
import threading
import time
from pathlib import Path

FILE = Path(r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ram-fydeos-gpt.raw.gz')
IP = sys.argv[1] if len(sys.argv) > 1 else '10.77.0.22'
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8000


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def do_GET(self):
        if self.path != '/ram-fydeos-gpt.raw.gz':
            self.send_response(404)
            self.end_headers()
            return
        sz = FILE.stat().st_size
        self.send_response(200)
        self.send_header('Content-Type', 'application/gzip')
        self.send_header('Content-Length', str(sz))
        self.send_header('Connection', 'close')
        self.end_headers()
        t0 = time.time()
        sent = 0
        try:
            with FILE.open('rb') as f:
                while True:
                    b = f.read(4 * 1024 * 1024)
                    if not b:
                        break
                    self.wfile.write(b)
                    sent += len(b)
                    if sent % (256 * 1024 * 1024) < 4 * 1024 * 1024:
                        print(f'SENT {sent//1024//1024} MB ({sent/1e6/max(time.time()-t0,0.1):.1f} MB/s)', flush=True)
            print(f'COMPLETE sent={sent} bytes in {time.time()-t0:.1f}s', flush=True)
        except Exception as e:
            print(f'SEND ERR after {sent} bytes: {e}', flush=True)

    def log_message(self, fmt, *args):
        print('HTTP ' + (fmt % args), flush=True)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


print(f'Serving {FILE} ({FILE.stat().st_size} bytes) on {IP}:{PORT}', flush=True)
srv = Server((IP, PORT), Handler)
srv.serve_forever()
