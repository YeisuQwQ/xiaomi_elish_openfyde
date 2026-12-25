import subprocess, paramiko, time, threading, http.server, socketserver, os
from pathlib import Path

# Serve rootfs.ext4 directly from WSL via HTTP on port 8005 (bind on 0.0.0.0 in WSL, and check if reachable from Windows/usb0).
# Important: WSL2 default networking NAT means tablet cannot reach WSL IP directly. We MUST make Windows host listen on 10.77.0.22:8005 and forward to WSL OR copy file to E: drive.
# Fastest reliable bridge: run HTTP server in Windows that proxies requests by reading from WSL via \\wsl.localhost UNC path? Windows Python can open '\\wsl.localhost\Debian\home\yeisu\disk-build-elish\rootfs.ext4' directly via SMB (9P) at ~80MB/s!
wsl_unc = r'\\wsl.localhost\Debian\home\yeisu\disk-build-elish\rootfs.ext4'
print('Checking WSL file via UNC from Windows:', os.path.exists(wsl_unc), os.path.getsize(wsl_unc) if os.path.exists(wsl_unc) else 0, flush=True)

# Start Windows HTTP server on port 8005 serving wsl_unc with Range support!
srv_code = r'''import socketserver, http.server, os
FILE_PATH = r'\\wsl.localhost\Debian\home\yeisu\disk-build-elish\rootfs.ext4'
class H(http.server.BaseHTTPRequestHandler):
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
        with open(FILE_PATH, 'rb', buffering=1024*1024) as f:
            f.seek(start)
            while remaining > 0:
                chunk = f.read(min(4*1024*1024, remaining))
                if not chunk: break
                self.wfile.write(chunk)
                remaining -= len(chunk)
class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True
S(('0.0.0.0', 8005), H).serve_forever()
'''
open(r'E:\AI2\tmp\serve_wsl_rootfs_8005.py', 'w').write(srv_code)
subprocess.Popen(['python', r'E:\AI2\tmp\serve_wsl_rootfs_8005.py'], creationflags=0x08000000, stdout=open(r'E:\AI2\tmp\srv8005.log', 'w'), stderr=open(r'E:\AI2\tmp\srv8005-err.log', 'w'))
time.sleep(2)

# Verify Windows server responds locally:
import urllib.request
r = urllib.request.urlopen('http://10.77.0.22:8005/rootfs', timeout=5)
print('Windows HTTP 8005 test status:', r.status, r.headers.get('Content-Length'), flush=True)
r.close()

# Now connect to tablet (still in RAM env with SSH), load UFS modules (already loaded or load), keep UFS awake, and run resumable C writer into /dev/sda36 on port 8005!
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)

sftp = c.open_sftp()
mdir = r'E:\AI2\tmp\elish-r150-cable\ramos-hw\ufs-modules-exact'
for name in ['ufshcd-core.ko', 'ufshcd-pltfrm.ko', 'ufs-qcom.ko']:
    try:
        sftp.put(os.path.join(mdir, name), '/tmp/' + name)
    except Exception as e:
        print('sftp err:', e)
sftp.close()

# Prepare /dev/sda36 node & UFS power on via simple commands (short timeout per step, no mount!)
init_cmd = '''export PATH=/usr/bin:/bin:/usr/sbin:/sbin
insmod /tmp/ufshcd-core.ko 2>/dev/null || true
insmod /tmp/ufshcd-pltfrm.ko 2>/dev/null || true
insmod /tmp/ufs-qcom.ko 2>/dev/null || true
sleep 4
echo on > /sys/bus/platform/devices/1d84000.ufshc/power/control 2>/dev/null || true
echo 0 > /sys/bus/platform/devices/1d84000.ufshc/auto_hibern8 2>/dev/null || true
python3 -c "import os; maj,minr=map(int,open('/sys/class/block/sda36/dev').read().split(':')); os.path.exists('/dev/sda36') or os.mknod('/dev/sda36',0o60600,os.makedev(maj,minr)); print('sda36 node ok',maj,minr)"
ls -la /dev/sda36
'''
_, so, _ = c.exec_command(init_cmd, timeout=25)
print(so.read().decode('utf-8', 'replace'), flush=True)
c.close()

# C resumable writer targeting port 8005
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
    FILE *log = fopen("/tmp/cw3_progress.txt", "w");
    setvbuf(log, NULL, _IONBF, 0);
    int blkfd = open("/dev/sda36", O_WRONLY);
    if (blkfd < 0) { fprintf(log, "ERR open block errno=%d\n", errno); return 2; }

    unsigned long long total_done = 0;
    unsigned long long target = 4294967296ULL;
    char buf[1024 * 1024];

    while (total_done < target) {
        int cs = socket(AF_INET, SOCK_STREAM, 0);
        struct timeval tv = {15, 0};
        setsockopt(cs, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
        struct sockaddr_in sa; memset(&sa, 0, sizeof(sa));
        sa.sin_family = AF_INET; sa.sin_port = htons(8005);
        inet_pton(AF_INET, "10.77.0.22", &sa.sin_addr);
        if (connect(cs, (struct sockaddr*)&sa, sizeof(sa)) != 0) {
            close(cs); sleep(2); continue;
        }
        char req[256];
        int rl = snprintf(req, sizeof(req), "GET /rootfs HTTP/1.1\r\nHost: 10.77.0.22\r\nRange: bytes=%llu-\r\nConnection: close\r\n\r\n", total_done);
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
            fprintf(log, "ERR bad HTTP: %.50s\n", hdr);
            close(cs); sleep(2); continue;
        }
        if (lseek(blkfd, (long long)total_done, SEEK_SET) < 0) { close(cs); break; }
        fprintf(log, "STREAMING FROM %llu MB\n", total_done/1024/1024);
        while (total_done < target) {
            int n = recv(cs, buf, sizeof(buf), 0);
            if (n <= 0) break;
            int off = 0;
            while (off < n) {
                ssize_t w = write(blkfd, buf + off, n - off);
                if (w <= 0) { fprintf(log, "ERR block write\n"); close(cs); close(blkfd); return 5; }
                off += w;
            }
            total_done += n;
            if ((total_done % (256ULL*1024*1024)) == 0 || total_done == target) {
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
    fprintf(log, "SUCCESS ALL 4GB WRITTEN\n");
    return 0;
}
'''
open(r'E:\AI2\tmp\cw3.c', 'w').write(c_src)
subprocess.run(['wsl.exe', '-d', 'Debian', '-u', 'root', '--', 'aarch64-linux-gnu-gcc', '-static', '-O2', '/mnt/e/AI2/tmp/cw3.c', '-o', '/mnt/e/AI2/tmp/cw3_bin'], check=True)

c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('10.77.0.1', username='root', password='<password>', timeout=8, look_for_keys=False, allow_agent=False)
sftp = c.open_sftp()
sftp.put(r'E:\AI2\tmp\cw3_bin', '/tmp/cw3')
sftp.chmod('/tmp/cw3', 0o755)
sftp.close()

_, ch_so, _ = c.exec_command('export PATH=/usr/bin:/bin:/usr/sbin:/sbin; /tmp/cw3 >/tmp/cw3_err.txt 2>&1 </dev/null &', timeout=5)
ch_so.channel.close()
c.close()

for t in range(90):
    time.sleep(5)
    try:
        cc = paramiko.SSHClient()
        cc.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        cc.connect('10.77.0.1', username='root', password='<password>', timeout=4, look_for_keys=False, allow_agent=False)
        sftp = cc.open_sftp()
        txt = ''
        try: txt = sftp.file('/tmp/cw3_progress.txt').read().decode()
        except Exception: pass
        sftp.close(); cc.close()
        last = txt.strip().splitlines()[-1] if txt.strip() else '(starting)'
        print(f'[{t*5+5}s] {last}', flush=True)
        if 'SUCCESS ALL 4GB' in txt or 'ERR' in txt:
            print('=== DISK FLASH FINAL ===\n' + txt, flush=True)
            break
    except Exception as e:
        print(f't={t} poll err {type(e).__name__}', flush=True)
