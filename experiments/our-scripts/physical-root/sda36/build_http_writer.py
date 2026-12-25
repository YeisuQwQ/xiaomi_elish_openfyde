from pathlib import Path
import subprocess as s
import gzip

code = r'''#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/klog.h>
#include <net/if.h>
#include <arpa/inet.h>
#include <netinet/in.h>

static void wfile(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { write(fd, v, strlen(v)); close(fd); }
}
static void mdir(const char *p) { mkdir(p, 0755); }

static void cfg_gadget(const char *udc) {
    const char *base = "/sys/kernel/config/usb_gadget/elishnet";
    mdir("/sys/kernel/config/usb_gadget");
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    mdir(base);
    wfile("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wfile("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0x00");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "0x00");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "0x00");
    mdir("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "ELISHRNDIS1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishRAM");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishRNDIS");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "0xFA");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "RNDIS");
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0");
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/qw_sign", "MSFT100");
    mdir("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/UDC", udc);
}

static void bring_up_usb0(void) {
    int sfd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr));
    strncpy(ifr.ifr_name, "usb0", IFNAMSIZ-1);
    struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
    sin->sin_family = AF_INET;
    inet_pton(AF_INET, "10.77.0.1", &sin->sin_addr);
    ioctl(sfd, SIOCSIFADDR, &ifr);
    inet_pton(AF_INET, "255.255.255.0", &sin->sin_addr);
    ioctl(sfd, SIOCSIFNETMASK, &ifr);
    ioctl(sfd, SIOCGIFFLAGS, &ifr);
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    ioctl(sfd, SIOCSIFFLAGS, &ifr);
    close(sfd);
}

static void read_file_into(const char *path, char *out, int maxlen) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) { snprintf(out, maxlen, "ERR open %s: errno=%d", path, errno); return; }
    int n = read(fd, out, maxlen - 1);
    if (n < 0) n = 0;
    out[n] = 0;
    close(fd);
}

static void handle_client(int cs) {
    char req[4096] = {0};
    int rl = 0;
    while (rl < 4000) {
        int n = recv(cs, req + rl, 1, 0);
        if (n <= 0) { close(cs); return; }
        rl += n;
        if (rl >= 4 && strcmp(req + rl - 4, "\r\n\r\n") == 0) break;
    }
    char method[16] = {0}, path[256] = {0};
    sscanf(req, "%15s %255s", method, path);
    bring_up_usb0();

    char reply_hdr[256];
    if (strcmp(path, "/partitions") == 0 || strcmp(path, "/") == 0) {
        char buf[32768] = {0};
        read_file_into("/proc/partitions", buf, sizeof(buf));
        strncat(buf, "\n--- BLOCKS ---\n", 32);
        DIR *d = opendir("/sys/class/block");
        if (d) {
            struct dirent *de;
            while ((de = readdir(d))) {
                if (de->d_name[0] == '.') continue;
                char p[256], sz[64] = {0}, dv[64] = {0};
                snprintf(p, sizeof(p), "/sys/class/block/%s/size", de->d_name); read_file_into(p, sz, 32);
                snprintf(p, sizeof(p), "/sys/class/block/%s/dev", de->d_name); read_file_into(p, dv, 32);
                char line[256]; snprintf(line, sizeof(line), "%s size=%s dev=%s\n", de->d_name, sz, dv);
                strncat(buf, line, sizeof(buf) - strlen(buf) - 2);
            }
            closedir(d);
        }
        snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 200 OK\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(buf));
        send(cs, reply_hdr, strlen(reply_hdr), 0);
        send(cs, buf, strlen(buf), 0);
    } else if (strcmp(path, "/dmesg") == 0) {
        char *buf = malloc(4 * 1024 * 1024);
        int n = klogctl(3 /*SYSLOG_ACTION_READ_ALL*/, buf, 4 * 1024 * 1024 - 1);
        if (n < 0) n = 0;
        buf[n] = 0;
        snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n", n);
        send(cs, reply_hdr, strlen(reply_hdr), 0);
        send(cs, buf, n, 0);
        free(buf);
    } else if (strncmp(path, "/load_ufs", 9) == 0) {
        char out[8192] = {0};
        const char *mods[3] = {"/lib/modules/ufshcd-core.ko", "/lib/modules/ufshcd-pltfrm.ko", "/lib/modules/ufs-qcom.ko"};
        for (int i = 0; i < 3; i++) {
            int fd = open(mods[i], O_RDONLY);
            if (fd >= 0) {
                long r = syscall(273, fd, "", 0);
                char m[256]; snprintf(m, sizeof(m), "insmod %s -> rc=%ld errno=%d\n", mods[i], r, errno);
                strcat(out, m);
                close(fd);
            } else {
                strcat(out, "module file missing\n");
            }
        }
        snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 200 OK\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(out));
        send(cs, reply_hdr, strlen(reply_hdr), 0);
        send(cs, out, strlen(out), 0);
    } else if (strncmp(path, "/write?", 7) == 0) {
        // Write HTTP body directly to specified block device: /write?dev=sda18
        char devname[32] = {0};
        char *p = strstr(path, "dev=");
        if (p) sscanf(p, "dev=%31[^ &]", devname);
        int blkfd = open("/proc/partitions", O_RDONLY);
        char pbuf[16384] = {0}; int pn = 0;
        if (blkfd >= 0) { pn = read(blkfd, pbuf, sizeof(pbuf)-1); close(blkfd); if (pn < 0) pn = 0; }
        pbuf[pn] = 0;
        int maj = -1, mnr = -1;
        char line[256];
        char *saveptr = NULL;
        for (char *tok = strtok_r(pbuf, "\n", &saveptr); tok; tok = strtok_r(NULL, "\n", &saveptr)) {
            int a = 0, b = 0; unsigned long blks = 0; char nm[64] = {0};
            if (sscanf(tok, "%d %d %lu %63s", &a, &b, &blks, nm) == 4) {
                if (strcmp(nm, devname) == 0) { maj = a; mnr = b; break; }
            }
        }
        if (maj < 0) {
            const char *err = "ERR_DEV_NOT_FOUND";
            snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 404 Not Found\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(err));
            send(cs, reply_hdr, strlen(reply_hdr), 0);
            send(cs, err, strlen(err), 0);
            close(cs);
            return;
        }
        char devpath[64];
        snprintf(devpath, sizeof(devpath), "/dev/%s", devname);
        unlink(devpath);
        mknod(devpath, S_IFBLK | 0600, makedev(maj, mnr));
        int outfd = open(devpath, O_WRONLY | O_TRUNC, 0);
        if (outfd < 0) {
            char err[128]; snprintf(err, sizeof(err), "ERR_OPEN_DEV errno=%d", errno);
            snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 500 Error\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(err));
            send(cs, reply_hdr, strlen(reply_hdr), 0); send(cs, err, strlen(err), 0);
            close(cs); return;
        }
        // Parse Content-Length
        unsigned long long clen = 0;
        char *cl = strstr(req, "Content-Length:");
        if (!cl) cl = strstr(req, "content-length:");
        if (cl) sscanf(cl, "%*s %llu", &clen);

        // Flush remaining request body bytes already in buffer? Since we read byte-by-byte until \r\n\r\n, 0 extra bytes buffered!
        unsigned long long received = 0;
        char buf[256 * 1024];
        while (received < clen) {
            ssize_t n = recv(cs, buf, sizeof(buf), 0);
            if (n <= 0) break;
            ssize_t off = 0;
            while (off < n) {
                ssize_t w = write(outfd, buf + off, n - off);
                if (w <= 0) { close(outfd); const char *e="WRITE_FAILED"; snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 500\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(e)); send(cs, reply_hdr, strlen(reply_hdr), 0); send(cs, e, strlen(e), 0); close(cs); return; }
                off += w;
            }
            received += n;
        }
        fsync(outfd);
        close(outfd);
        sync();
        char ok[256];
        int ol = snprintf(ok, sizeof(ok), "WRITE_OK device=%s bytes=%llu", devpath, received);
        snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n", ol);
        send(cs, reply_hdr, strlen(reply_hdr), 0); send(cs, ok, ol, 0);
    } else {
        const char *notf = "UNKNOWN";
        snprintf(reply_hdr, sizeof(reply_hdr), "HTTP/1.1 404\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(notf));
        send(cs, reply_hdr, strlen(reply_hdr), 0); send(cs, notf, strlen(notf), 0);
    }
    close(cs);
}

int main(void) {
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);

    // Bring up RNDIS gadget FIRST before anything else!
    DIR *udc_dir = opendir("/sys/class/udc");
    char udc_name[128] = "";
    if (udc_dir) {
        struct dirent *de;
        while ((de = readdir(udc_dir))) { if (de->d_name[0] != '.') { strncpy(udc_name, de->d_name, sizeof(udc_name)-1); break; } }
        closedir(udc_dir);
    }
    if (udc_name[0]) cfg_gadget(udc_name);
    for (int i = 0; i < 8; i++) { sleep(1); bring_up_usb0(); }

    int ls = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1; setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in sa; memset(&sa, 0, sizeof(sa));
    sa.sin_family = AF_INET; sa.sin_addr.s_addr = htonl(INADDR_ANY); sa.sin_port = htons(8080);
    if (bind(ls, (struct sockaddr*)&sa, sizeof(sa)) == 0) listen(ls, 5);
    for (;;) {
        int cs = accept(ls, NULL, NULL);
        if (cs >= 0) handle_client(cs);
    }
    return 0;
}
'''
Path('/mnt/e/AI2/tmp/http_writer.c').write_text(code)

import subprocess
subprocess.run(['bash', '-c', 'rm -rf /tmp/hrd; mkdir -p /tmp/hrd/lib/modules; cp /mnt/e/AI2/tmp/elish-r150-cable/ufs-modules/*.ko /tmp/hrd/lib/modules/'], check=True)
r = subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/http_writer.c', '-o', '/tmp/hrd/init'], capture_output=True, text=True)
print('compile rc', r.returncode, r.stderr[:500])
assert r.returncode == 0

out = bytearray()
ino = 1
for p in sorted(Path('/tmp/hrd').rglob('*')):
    rel = str(p.relative_to('/tmp/hrd')).encode()
    if p.is_dir():
        mode = 0o40755; data_b = b''
    else:
        mode = 0o100755; data_b = p.read_bytes()
    nb = rel + b'\x00'
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' + f'{len(data_b):08x}' + f'{0:08x}' * 4 + f'{len(nb):08x}' + f'{0:08x}').encode()
    out.extend(hdr + nb)
    while len(out) % 4: out.append(0)
    out.extend(data_b)
    while len(out) % 4: out.append(0)
    ino += 1
nb = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*32 + f'{len(nb):08x}' + '0'*8).encode() + nb)
while len(out) % 4: out.append(0)
out.extend(b'\x00' * 512)
gz = gzip.compress(bytes(out), compresslevel=6, mtime=0)
Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/http-writer.cpio.gz').write_bytes(gz)

# Pack into boot.img with UFS kernel Image
W = Path('/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/kernel-cable-stage0.gsimzx55/linux-src')
kernel = (W/'arch/arm64/boot/Image').read_bytes()
import sys
sys.path.insert(0, '/mnt/e/AI2/tmp')
from elish04_cable_verify import STOCK_MKBOOTIMG
work = Path('/tmp/mkhttpw')
work.mkdir(parents=True, exist_ok=True)
(w := work/'k').write_bytes(kernel)
(rf := work/'r').write_bytes(gz)
out_img = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/http-writer-boot.img')
cmdline = 'root=/dev/ram0 rw rdinit=/init console=tty0 console=ttyAMA0,115200 loglevel=7 acpi=off clk_ignore_unused pd_ignore_unused'
ver, patch = 503318076 >> 11, 503318076 & 0x7ff
year, month = 2000 + ((patch >> 4) & 0x7f), patch & 0xf
import subprocess as sp
r = sp.run(['python3', '-B', str(STOCK_MKBOOTIMG), '--header_version', '3', '--kernel', str(w), '--ramdisk', str(rf),
           '--os_version', f'{(ver>>14)&0x7f}.{(ver>>7)&0x7f}.{ver&0x7f}', '--os_patch_level', f'{year}-{month:02d}',
           '--cmdline', cmdline, '-o', str(out_img)], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
print('HTTP writer boot image ready:', out_img, out_img.stat().st_size)
