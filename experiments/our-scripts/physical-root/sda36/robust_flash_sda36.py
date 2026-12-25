import subprocess, paramiko, time

# C writer with automatic seek + retry per 4MB block: even if network drops, it reconnects and resumes at exact written offset!
c_src = r'''#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <errno.h>

int main(void) {
    FILE *log = fopen("/tmp/cw2_progress.txt", "w");
    setvbuf(log, NULL, _IONBF, 0);
    const char *dev = "/dev/sda36";
    int blkfd = open(dev, O_WRONLY);
    if (blkfd < 0) { fprintf(log, "ERR open block\n"); return 2; }

    unsigned long long total_done = 0;
    unsigned long long target = 4294967296ULL; // 4 GiB
    char buf[1024 * 1024];

    while (total_done < target) {
        int cs = socket(AF_INET, SOCK_STREAM, 0);
        struct timeval tv = {15, 0};
        setsockopt(cs, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        setsockopt(cs, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
        struct sockaddr_in sa; memset(&sa, 0, sizeof(sa));
        sa.sin_family = AF_INET; sa.sin_port = htons(8002);
        inet_pton(AF_INET, "10.77.0.22", &sa.sin_addr);
        if (connect(cs, (struct sockaddr*)&sa, sizeof(sa)) != 0) {
            close(cs); sleep(2); continue;
        }
        char req[256];
        int rl = snprintf(req, sizeof(req), "GET /rootfs.raw HTTP/1.1\r\nHost: 10.77.0.22\r\nRange: bytes=%llu-\r\nConnection: close\r\n\r\n", total_done);
        send(cs, req, rl, 0);

        char hdr[2048]; int hl = 0;
        while (hl < 2000) {
            int r = recv(cs, hdr + hl, 1, 0);
            if (r <= 0) break;
            hl += r;
            if (hl >= 4 && strcmp(hdr + hl - 4, "\r\n\r\n") == 0) break;
        }
        hdr[hl] = 0;
        if (strstr(hdr, "200 OK") == NULL && strstr(hdr, "206 Partial") == NULL) {
            fprintf(log, "ERR bad HTTP status: %.60s\n", hdr);
            close(cs); sleep(2); continue;
        }
        // Verify Content-Range start if 206
        if (strstr(hdr, "206 Partial")) {
            char *cr = strstr(hdr, "bytes ");
            if (cr) {
                unsigned long long start_byte = strtoull(cr + 6, NULL, 10);
                if (start_byte != total_done) {
                    fprintf(log, "WARN range mismatch got %llu expected %llu\n", start_byte, total_done);
                    close(cs); sleep(1); continue;
                }
            }
        }

        fprintf(log, "RESUME FROM %llu MB\n", total_done / 1024 / 1024);
        if (lseek(blkfd, (long long)total_done, SEEK_SET) < 0) { close(cs); break; }

        int failed = 0;
        while (total_done < target) {
            int n = recv(cs, buf, sizeof(buf), 0);
            if (n <= 0) { failed = 1; break; }
            int off = 0;
            while (off < n) {
                ssize_t w = write(blkfd, buf + off, n - off);
                if (w <= 0) { fprintf(log, "ERR block write errno=%d\n", errno); close(cs); close(blkfd); return 5; }
                off += w;
            }
            total_done += n;
            if ((total_done % (128ULL*1024*1024)) == 0 || total_done == target) {
                fsync(blkfd);
                fprintf(log, "WROTE_TOTAL %llu MB\n", total_done / 1024 / 1024);
            }
        }
        close(cs);
        if (total_done >= target) break;
        sleep(2);
    }

    fsync(blkfd);
    close(blkfd);
    sync();
    fprintf(log, "SUCCESS ALL 4GB WRITTEN total=%llu\n", total_done);
    return 0;
}
'''
open(r'E:\AI2\tmp\resume_writer.c', 'w').write(c_src)
subprocess.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/resume_writer.c', '-o', '/mnt/e/AI2/tmp/resume_writer_bin'], check=True)

# Ensure PC HTTP server 8002 is running with Range support (Python SimpleHTTPRequestHandler in 3.15 doesn't support Range natively -> write a tiny Range-capable server on port 8003!)
range_server_py = r'''import socketserver, http.server, os

FILE_PATH = r'E:\AI2\tmp\elish-r150-cable\disk-install\rootfs.raw'

class RangeHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def do_GET(self):
        sz = os.path.getsize(FILE_PATH)
        start = 0
        rh = self.headers.get('Range')
        if rh and rh.startswith('bytes='):
            start = int(rh[6:].split('-')[0])
        remaining = sz - start
        code = 206 if start > 0 else 200
        self.send_response(code)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Length', str(remaining))
        if start > 0:
            self.send_header('Content-Range', f'bytes {start}-{sz-1}/{sz}')
        self.send_header('Connection', 'close')
        self.end_headers()
        with open(FILE_PATH, 'rb') as f:
            f.seek(start)
            while remaining > 0:
                chunk = f.read(min(4*1024*1024, remaining))
                if not chunk: break
                self.wfile.write(chunk)
                remaining -= len(chunk)

class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

S(('0.0.0.0', 8004), RangeHandler).serve_forever()
'''
open(r'E:\AI2\tmp\range_http_server.py', 'w').write(range_server_py)
# Change C code port to 8004 and compile
c_src = c_src.replace('htons(8002)', 'htons(8004)')
open(r'E:\AI2\tmp\resume_writer.c', 'w').write(c_src)
subprocess.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/resume_writer.c', '-o', '/mnt/e/AI2/tmp/resume_writer_bin'], check=True)

subprocess.Popen(['python', r'E:\AI2\tmp\range_http_server.py'], creationflags=0x08000000, stdout=open(r'E:\AI2\tmp\range8004.log', 'w'), stderr=open(r'E:\AI2\tmp\range8004-err.log', 'w'))
time.sleep(2)

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\resume_writer_bin', '/tmp/resume_writer')
sftp.chmod('/tmp/resume_writer', 0o755)
sftp.close()

_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/resume_writer >/tmp/rw_stderr.txt 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

print('Resumable writer started on tablet. Monitoring to 4096 MB...', flush=True)
for t in range(120):
    time.sleep(5)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, look_for_keys=False, allow_agent=False)
        sftp = cc.open_sftp()
        txt = ''
        try: txt = sftp.file('/tmp/cw2_progress.txt').read().decode()
        except Exception: pass
        sftp.close(); cc.close()
        last = txt.strip().splitlines()[-1] if txt.strip() else '(starting)'
        print(f'[{t*5+5}s] {last}', flush=True)
        if 'SUCCESS ALL 4GB' in txt or 'FATAL' in txt:
            print('=== WRITE COMPLETE ===\n' + txt, flush=True)
            break
    except Exception as e:
        print(f't={t} poll err ({type(e).__name__})', flush=True)
