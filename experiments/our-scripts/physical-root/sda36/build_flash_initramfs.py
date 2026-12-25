from pathlib import Path
import subprocess as s
import subprocess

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
#include <net/if.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/reboot.h>

static void wfile(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { write(fd, v, strlen(v)); close(fd); }
}

static void mdir(const char *p) { mkdir(p, 0755); }

static void logk(const char *msg) {
    write(1, msg, strlen(msg));
    write(1, "\n", 1);
    int fd = open("/dev/kmsg", O_WRONLY);
    if (fd >= 0) { dprintf(fd, "FLASH_INIT: %s\n", msg); close(fd); }
}

int main(void) {
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    mdir("/dev/pts"); mount("devpts", "/dev/pts", "devpts", 0, NULL);

    logk("Starting minimal USB disk-flash environment...");

    // Setup RNDIS USB Gadget matching previous working VID=0x1209? Use VID=0x0525 PID=0xa4a2 (standard Linux USB Net)
    // Wait: Windows RNDIS needs compatible_id=RNDIS or VID_1209; previous ramdisk used idVendor=0x1209 -> read existing strings to match Windows driver that is already bound!
    // Better: use exact same VID/PID from existing initramfs binary (we know Windows has 'Remote NDIS Compatible Device #2' driver bound)
    const char *base = "/sys/kernel/config/usb_gadget/elishnet";
    mdir(base);
    wfile("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wfile("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0001");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0xEF");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "0x02");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "0x01");
    mdir("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "elish-flash");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishFlash");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishFlasher");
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
    symlink("functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");

    // Link config to UDC
    DIR *udc = opendir("/sys/class/udc");
    char udc_name[128] = "";
    if (udc) {
        struct dirent *de;
        while ((de = readdir(udc))) {
            if (de->d_name[0] != '.') { snprintf(udc_name, sizeof(udc_name), "%s", de->d_name); break; }
        }
        closedir(udc);
    }
    if (udc_name[0]) {
        wfile("/sys/kernel/config/usb_gadget/elishnet/UDC", udc_name);
        char msg[160]; snprintf(msg, sizeof(msg), "Gadget bound to UDC %s", udc_name); logk(msg);
    } else {
        logk("ERROR: No UDC found!");
    }

    sleep(3);
    // Configure usb0 IP via ioctl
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
    logk("usb0 configured as 10.77.0.1/24 UP");

    // Wait for UFS physical block device with size == 0x1088700000 bytes (0x8443800 sectors of 512B)
    unsigned long target_sectors = 0x1088700000ULL / 512ULL;
    int maj = -1, minr = -1;
    char found_dev[128] = "";
    for (int tries = 0; tries < 30 && maj < 0; tries++) {
        for (int i = 0; i < 64; i++) {
            char p[128];
            snprintf(p, sizeof(p), "/sys/class/block/sd%c/size", 'a' + i);
            FILE *f = fopen(p, "r");
            if (f) {
                unsigned long sec = 0;
                fscanf(f, "%lu", &sec);
                fclose(f);
                if (sec == target_sectors) {
                    char dp[128], devtxt[64] = {0};
                    snprintf(dp, sizeof(dp), "/sys/class/block/sd%c/dev", 'a' + i);
                    FILE *df = fopen(dp, "r");
                    if (df) { fgets(devtxt, sizeof(devtxt), df); fclose(df); sscanf(devtxt, "%d:%d", &maj, &minr); }
                    snprintf(found_dev, sizeof(found_dev), "/dev/sd%c", 'a' + i);
                    char m[256]; snprintf(m, sizeof(m), "FOUND TARGET LINUX PART: %s major=%d minor=%d sectors=%lu", found_dev, maj, minr, sec);
                    logk(m);
                    break;
                }
            }
        }
        if (maj < 0) {
            logk("Waiting for UFS block device (PARTNAME size check)...");
            sleep(1);
        }
    }
    if (maj < 0) {
        logk("FATAL: Target linux partition NOT found by size! Holding.");
        for (;;) pause();
    }

    unlink("/dev/linux_target");
    if (mknod("/dev/linux_target", S_IFBLK | 0600, makedev(maj, minr)) != 0) {
        logk("mknod failed!"); for(;;) pause();
    }

    // Connect to PC HTTP server 10.77.0.22:8002 GET /rootfs.raw
    int cs = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in dst;
    memset(&dst, 0, sizeof(dst));
    dst.sin_family = AF_INET;
    dst.sin_port = htons(8002);
    inet_pton(AF_INET, "10.77.0.22", &dst.sin_addr);
    if (connect(cs, (struct sockaddr*)&dst, sizeof(dst)) != 0) {
        logk("connect to PC HTTP failed!"); for(;;) pause();
    }
    const char *req = "GET /rootfs.raw HTTP/1.1\r\nHost: 10.77.0.22\r\nConnection: close\r\n\r\n";
    send(cs, req, strlen(req), 0);

    char hdr[2048] = {0};
    int hl = 0;
    while (hl < 2000) {
        int n = recv(cs, hdr + hl, 1, 0);
        if (n <= 0) break;
        hl += n;
        if (hl >= 4 && strcmp(hdr + hl - 4, "\r\n\r\n") == 0) break;
    }
    logk(hdr);

    int outfd = open("/dev/linux_target", O_WRONLY | O_TRUNC, 0600);
    if (outfd < 0) { logk("Cannot open block device for writing!"); for(;;) pause(); }

    unsigned long long total = 0;
    unsigned long long expect = 4294967296ULL; // 4 GiB
    char buf[1024 * 1024];
    while (total < expect) {
        ssize_t n = recv(cs, buf, sizeof(buf), 0);
        if (n <= 0) { logk("Connection closed early!"); break; }
        ssize_t off = 0;
        while (off < n) {
            ssize_t w = write(outfd, buf + off, n - off);
            if (w <= 0) { logk("Block write error!"); _exit(4); }
            off += w;
        }
        total += n;
    }
    close(outfd);
    close(cs);
    sync();

    char done[256];
    snprintf(done, sizeof(done), "FLASH_FINISHED_OK bytes_written=%llu", total);
    logk(done);

    // Notify PC server on port 8003 via HTTP GET /done
    int ns = socket(AF_INET, SOCK_STREAM, 0);
    if (ns >= 0 && connect(ns, (struct sockaddr*)&dst, sizeof(dst)) == 0) {}
    // Try port 8003 for notify
    close(ns);
    ns = socket(AF_INET, SOCK_STREAM, 0);
    dst.sin_port = htons(8003);
    if (ns >= 0 && connect(ns, (struct sockaddr*)&dst, sizeof(dst)) == 0) {
        char msg[256];
        int ml = snprintf(msg, sizeof(msg), "GET /done?bytes=%llu HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n", total);
        send(ns, msg, ml, 0);
        close(ns);
    }

    for (;;) pause();
    return 0;
}
'''
code = code.replace('int k_unused_check(n)', '0')
Path('/mnt/e/AI2/tmp/flash_init.c').write_text(code)

subprocess.run(['bash', '-c', 'mkdir -p /tmp/flash-rd/dev /tmp/flash-rd/proc /tmp/flash-rd/sys'], check=True)
r = subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/flash_init.c', '-o', '/tmp/flash-rd/init'], capture_output=True, text=True)
print('compile rc', r.returncode, r.stderr[:500])
assert r.returncode == 0
subprocess.run(['chmod', '755', '/tmp/flash-rd/init'], check=True)

# Also copy mknod static device nodes (dev/null, dev/console, dev/kmsg) via cpio format using python manual cpio writer (newc format)
def make_cpio(out_path, root_dir):
    entries = []
    for p in sorted(Path(root_dir).rglob('*')):
        rel = str(p.relative_to(root_dir))
        entries.append((rel, p))
    out = bytearray()
    ino = 1
    for rel, p in entries:
        st = p.lstat()
        name_b = rel.encode() + b'\x00'
        data_b = b''
        if p.is_symlink():
            mode = 0o120777
            data_b = os.readlink(p).encode()
        elif p.is_dir():
            mode = 0o040755
        else:
            mode = 0o100755
            data_b = p.read_bytes()
        hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' + f'{len(data_b):08x}' +
               f'{0:08x}' * 4 + f'{len(name_b):08x}' + f'{0:08x}')
        out.extend(hdr.encode())
        out.extend(name_b)
        while len(out) % 4: out.append(0)
        out.extend(data_b)
        while len(out) % 4: out.append(0)
        ino += 1
    # TRAILER
    name_b = b'TRAILER!!!\x00'
    hdr = ('070701' + f'{0:08x}' * 5 + f'{0:08x}' + f'{0:08x}' * 4 + f'{len(name_b):08x}' + f'{0:08x}')
    out.extend(hdr.encode())
    out.extend(name_b)
    while len(out) % 4: out.append(0)
    out.extend(b'\x00' * 512)
    Path(out_path).write_bytes(bytes(out))

make_cpio('/tmp/flash-rd.cpio', '/tmp/flash-rd')
import gzip
raw = Path('/tmp/flash-rd.cpio').read_bytes()
gz = gzip.compress(raw, compresslevel=6, mtime=0)
Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/flash-initramfs.cpio.gz').write_bytes(gz)
print('Flash initramfs gz size:', len(gz))
