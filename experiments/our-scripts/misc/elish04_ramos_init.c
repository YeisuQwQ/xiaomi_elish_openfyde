#define _GNU_SOURCE
#include <arpa/inet.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <linux/loop.h>
#include <linux/reboot.h>
#include <net/if.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/klog.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>

#define EXPECTED_RAW_SIZE 3160408064ULL

static int efd = -1;
static int dirfd_root = -1;
static int dirfd_newroot = -1;
static char status_line[512] = "BOOT START";
static time_t last_status_write = 0;
static char last_status_msg[512] = {0};

static void write_status_file(const char *s) {
    if (dirfd_root >= 0) {
        int fd = openat(dirfd_root, "dev/ramos_status.txt", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
        if (fd >= 0) { write(fd, s, strlen(s)); close(fd); }
    }
    int fd = open("/dev/ramos_status.txt", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd >= 0) { write(fd, s, strlen(s)); close(fd); }
}

static void milestone(const char *fmt, ...) {
    char msg[460];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    for (char *p = msg; *p; ++p) if (*p < 32 || *p > 126) *p = ' ';
    snprintf(status_line, sizeof(status_line), "%s", msg);
    snprintf(last_status_msg, sizeof(last_status_msg), "%s", msg);
    last_status_write = time(NULL);
    write_status_file(msg);
    char line[500];
    int n = snprintf(line, sizeof(line), "RAMOS %s\n", msg);
    if (n > 0 && efd >= 0) (void)!write(efd, line, n);
}

static void progress(const char *s) {
    snprintf(status_line, sizeof(status_line), "%s", s);
    time_t now = time(NULL);
    if (now != last_status_write && strncmp(s, last_status_msg, 30) != 0) {
        snprintf(last_status_msg, sizeof(last_status_msg), "%s", s);
        last_status_write = now;
        write_status_file(s);
    }
}

static void reboot_bootloader_now(void) {
    sync();
    sleep(1);
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
}

static int wstr(const char *path, const char *val) {
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0) return -errno;
    ssize_t n = write(fd, val, strlen(val));
    close(fd);
    return n < 0 ? -errno : 0;
}

static void config_net(const char *ifname, const char *ip) {
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s < 0) return;
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr));
    snprintf(ifr.ifr_name, IFNAMSIZ, "%s", ifname);
    struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
    sin->sin_family = AF_INET;
    inet_pton(AF_INET, ip, &sin->sin_addr);
    ioctl(s, SIOCSIFADDR, &ifr);
    ioctl(s, SIOCGIFFLAGS, &ifr);
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    ioctl(s, SIOCSIFFLAGS, &ifr);
    close(s);
}

static int setup_rndis(void) {
    mkdir("/sys/kernel/config", 0755);
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    const char *g = "/sys/kernel/config/usb_gadget/elishnet";
    if (mkdir(g, 0777) != 0 && errno != EEXIST) return -1;
    wstr("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wstr("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020");
    wstr("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0xef");
    wstr("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "0x04");
    wstr("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "0x01");
    wstr("/sys/kernel/config/usb_gadget/elishnet/bMaxPacketSize0", "64");
    mkdir("/sys/kernel/config/usb_gadget/elishnet/strings/0x409", 0777);
    wstr("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "elishrndis1");
    wstr("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "Xiaomi");
    wstr("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "elish-rndis");
    mkdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", 0777);
    mkdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409", 0777);
    wstr("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "rndis");
    wstr("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wstr("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "250");
    mkdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", 0777);
    symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    DIR *od = opendir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    if (od) {
        struct dirent *oe;
        while ((oe = readdir(od))) {
            if (oe->d_name[0] == '.') continue;
            char ip[320], cp[320];
            snprintf(ip, sizeof(ip), "/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/%.64s/compatible_id", oe->d_name);
            snprintf(cp, sizeof(cp), "/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/%.64s/sub_compatible_id", oe->d_name);
            wstr(ip, "RNDIS");
            wstr(cp, "5162001");
        }
        closedir(od);
    }
    symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wstr("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb");
    sleep(2);
    DIR *nd = opendir("/sys/class/net");
    int found = 0;
    if (nd) {
        struct dirent *e;
        while ((e = readdir(nd))) {
            if (e->d_name[0] == '.' || !strcmp(e->d_name, "lo")) continue;
            char shortn[16];
            snprintf(shortn, sizeof(shortn), "%.15s", e->d_name);
            config_net(shortn, "10.77.0.1");
            found++;
        }
        closedir(nd);
    }
    milestone("RNDIS ready nics=%d ip=10.77.0.1", found);
    return found ? 0 : -1;
}

static int stream_http_to_gzinflate(const char *ip, int port, const char *path, const char *raw_path, uint64_t expected_raw) {
    int s = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in sa = {0};
    sa.sin_family = AF_INET; sa.sin_port = htons(port);
    inet_pton(AF_INET, ip, &sa.sin_addr);
    int ok = 0;
    for (int i = 0; i < 60; i++) {
        if (connect(s, (struct sockaddr *)&sa, sizeof(sa)) == 0) { ok = 1; break; }
        usleep(500000);
    }
    if (!ok) { milestone("HTTP connect failed"); close(s); return -1; }

    char req[512];
    int rn = snprintf(req, sizeof(req), "GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n", path, ip);
    write(s, req, rn);

    char hdr[8192]; size_t hp = 0; int done = 0;
    struct timeval tv = {20, 0};
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    while (hp < sizeof(hdr) - 1) {
        ssize_t n = recv(s, hdr + hp, 1, 0);
        if (n <= 0) { milestone("HTTP header recv failed n=%d", (int)n); close(s); return -1; }
        hp++;
        if (hp >= 4 && hdr[hp-4]=='\r' && hdr[hp-3]=='\n' && hdr[hp-2]=='\r' && hdr[hp-1]=='\n') { done = 1; break; }
    }
    hdr[hp] = 0;
    if (!done) { close(s); return -1; }
    long long clen = -1; int status = 0;
    sscanf(hdr, "HTTP/%*s %d", &status);
    for (char *p = hdr; *p; p++) if (strncasecmp(p, "Content-Length:", 15) == 0) clen = strtoll(p + 15, NULL, 10);
    milestone("HTTP connected status=%d clen=%lld", status, clen);

    int out = open(raw_path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
    if (out < 0) { close(s); return -1; }

    z_stream zs;
    memset(&zs, 0, sizeof(zs));
    inflateInit2(&zs, 15 + 16);

    static unsigned char inbuf[262144];
    static unsigned char outbuf[2097152];
    long long net_got = 0;
    uint64_t total_out = 0;
    int ret = Z_OK;
    int eof_net = 0;

    while (1) {
        if (zs.avail_in == 0 && !eof_net) {
            ssize_t n = recv(s, inbuf, sizeof(inbuf), 0);
            if (n < 0) { milestone("socket recv errno=%d net=%lld", errno, net_got); break; }
            if (n == 0) eof_net = 1;
            else { zs.next_in = inbuf; zs.avail_in = (uInt)n; net_got += n; }
        }
        zs.next_out = outbuf;
        zs.avail_out = sizeof(outbuf);
        ret = inflate(&zs, Z_NO_FLUSH);
        size_t produced = sizeof(outbuf) - zs.avail_out;
        if (produced > 0) {
            size_t allz = 1;
            const unsigned long *w = (const unsigned long *)outbuf;
            size_t nw = produced / sizeof(unsigned long);
            for (size_t i = 0; i < nw; i++) if (w[i] != 0UL) { allz = 0; break; }
            if (allz) {
                for (size_t i = nw * sizeof(unsigned long); i < produced; i++) if (outbuf[i]) { allz = 0; break; }
            }
            if (allz) {
                if (lseek(out, (off_t)produced, SEEK_CUR) < 0) break;
            } else {
                size_t off = 0;
                while (off < produced) {
                    ssize_t w = write(out, outbuf + off, produced - off);
                    if (w <= 0) { milestone("raw write fail at %llu errno=%d", (unsigned long long)total_out, errno); break; }
                    off += (size_t)w;
                }
            }
            total_out += produced;
            char pb[160];
            snprintf(pb, sizeof(pb), "Download+Inflate %.1f%% (net %lld/%lld MB, raw %llu/%llu MB)",
                     100.0 * total_out / expected_raw, net_got >> 20, clen >> 20,
                     (unsigned long long)(total_out >> 20), (unsigned long long)(expected_raw >> 20));
            progress(pb);
        }
        if (ret == Z_STREAM_END) break;
        if (ret != Z_OK) { milestone("inflate error ret=%d msg=%s", ret, zs.msg ? zs.msg : ""); break; }
        if (eof_net && zs.avail_in == 0 && produced == 0) { milestone("unexpected EOF net=%lld", net_got); break; }
    }
    inflateEnd(&zs);
    close(s);
    ftruncate(out, (off_t)total_out);
    fsync(out);
    close(out);
    struct stat st;
    uint64_t fsize = stat(raw_path, &st) == 0 ? (uint64_t)st.st_size : 0;
    milestone("Inflate DONE ret=%d net=%lld fsize=%llu expected=%llu", ret, net_got, (unsigned long long)fsize, (unsigned long long)expected_raw);
    if (ret == Z_STREAM_END && fsize == expected_raw) return 0;
    return -1;
}

static int mknod_from_sys(const char *sys_dev_path, const char *node_path, mode_t mode) {
    char buf[64] = {0};
    int fd = open(sys_dev_path, O_RDONLY);
    if (fd < 0) return -1;
    ssize_t n = read(fd, buf, 63);
    close(fd);
    if (n <= 0) return -1;
    unsigned maj = 0, min = 0;
    if (sscanf(buf, "%u:%u", &maj, &min) != 2) return -1;
    unlink(node_path);
    if (mknod(node_path, mode, makedev(maj, min))) return -errno;
    return 0;
}

static int setup_loop_for(const char *backing, char *p1_node, size_t p1sz, char *p36_node, size_t p36sz) {
    for (int i = 0; i < 16; i++) {
        char sysctl[128];
        snprintf(sysctl, sizeof(sysctl), "/sys/block/loop%d/dev", i);
        if (access(sysctl, F_OK)) continue;
        char loop_node[64];
        snprintf(loop_node, sizeof(loop_node), "/dev/loop%d", i);
        mknod_from_sys(sysctl, loop_node, S_IFBLK | 0600);
        int lfd = open(loop_node, O_RDWR | O_CLOEXEC);
        if (lfd < 0) continue;

        char s1[64], s36[64];
        snprintf(s1, sizeof(s1), "/sys/block/loop%d/loop%dp1/dev", i, i);
        snprintf(s36, sizeof(s36), "/sys/block/loop%d/loop%dp36/dev", i, i);
        if (access(s1, F_OK) == 0 && access(s36, F_OK) == 0) {
            char np1[64], np36[64];
            snprintf(np1, sizeof(np1), "/dev/loop%dp1", i);
            snprintf(np36, sizeof(np36), "/dev/loop%dp36", i);
            if (mknod_from_sys(s1, np1, S_IFBLK|0600)==0 && mknod_from_sys(s36, np36, S_IFBLK|0600)==0) {
                snprintf(p1_node, p1sz, "%s", np1);
                snprintf(p36_node, p36sz, "%s", np36);
                close(lfd);
                return i;
            }
        }

        struct loop_config lc;
        memset(&lc, 0, sizeof(lc));
        int bfd = open(backing, O_RDWR | O_CLOEXEC);
        if (bfd < 0) { close(lfd); return -1; }
        lc.fd = (unsigned int)bfd;
        lc.block_size = 512;
        lc.info.lo_flags = LO_FLAGS_PARTSCAN;
        if (ioctl(lfd, LOOP_CONFIGURE, &lc) < 0) {
            if (ioctl(lfd, LOOP_SET_FD, bfd) == 0) {
                struct loop_info64 info;
                memset(&info, 0, sizeof(info));
                ioctl(lfd, LOOP_GET_STATUS64, &info);
                info.lo_flags |= LO_FLAGS_PARTSCAN;
                ioctl(lfd, LOOP_SET_STATUS64, &info);
                ioctl(lfd, BLKRRPART, 0);
            } else { close(bfd); close(lfd); return -1; }
        }
        close(bfd);
        close(lfd);
        for (int tries = 0; tries < 50; tries++) {
            char np1[64], np36[64];
            snprintf(np1, sizeof(np1), "/dev/loop%dp1", i);
            snprintf(np36, sizeof(np36), "/dev/loop%dp36", i);
            if (mknod_from_sys(s1, np1, S_IFBLK|0600)==0 && mknod_from_sys(s36, np36, S_IFBLK|0600)==0) {
                snprintf(p1_node, p1sz, "%s", np1);
                snprintf(p36_node, p36sz, "%s", np36);
                milestone("Loop %s attached p1=%s p36=%s", loop_node, np1, np36);
                return i;
            }
            usleep(100000);
        }
    }
    return -1;
}

static int read_full_at(int dfd, const char *rel, char *buf, size_t cap) {
    int fd = openat(dfd, rel, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    struct stat st;
    size_t pos = 0;
    if (fstat(fd, &st) == 0 && st.st_size > (off_t)(cap / 2) && S_ISREG(st.st_mode)) {
        lseek(fd, st.st_size - cap / 2, SEEK_SET);
    }
    ssize_t n;
    while (pos < cap - 4096 && (n = read(fd, buf + pos, cap - pos - 4096)) > 0) pos += (size_t)n;
    close(fd);
    buf[pos] = 0;
    return (int)pos;
}

static void serve_http_loop(void) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET; a.sin_port = htons(8080); a.sin_addr.s_addr = INADDR_ANY;
    if (bind(fd, (struct sockaddr *)&a, sizeof(a)) != 0 || listen(fd, 16) != 0) _exit(0);
    char *buf = malloc(768 * 1024);
    if (!buf) _exit(0);
    /* Also open UDP 9999 listener via nonblocking poll inside accept loop? Simpler: spawn a separate tiny fork that listens on UDP 9999 for REBOOT_FB */
    pid_t up = fork();
    if (up == 0) {
        int ufd = socket(AF_INET, SOCK_DGRAM, 0);
        struct sockaddr_in ua = {0};
        ua.sin_family = AF_INET; ua.sin_port = htons(9999); ua.sin_addr.s_addr = INADDR_ANY;
        if (ufd >= 0 && bind(ufd, (struct sockaddr *)&ua, sizeof(ua)) == 0) {
            char ubuf[256];
            for (;;) {
                ssize_t un = recv(ufd, ubuf, sizeof(ubuf) - 1, 0);
                if (un <= 0) continue;
                ubuf[un] = 0;
                if (strstr(ubuf, "REBOOT_FB")) reboot_bootloader_now();
            }
        }
        _exit(0);
    }
    for (;;) {
        int c = accept(fd, NULL, NULL);
        if (c < 0) continue;
        pid_t cpid = fork();
        if (cpid > 0) { close(c); continue; }
        if (cpid == 0) close(fd);
        struct timeval stv = {3, 0};
        setsockopt(c, SOL_SOCKET, SO_SNDTIMEO, &stv, sizeof(stv));
        setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, &stv, sizeof(stv));
        char req[512];
        ssize_t rn = recv(c, req, sizeof(req) - 1, 0);
        if (rn < 0) rn = 0;
        req[rn] = 0;

        if (strstr(req, "GET /reboot") == req) {
            const char *b = "REBOOTING\n";
            char h[128];
            int hn = snprintf(h, sizeof(h), "HTTP/1.0 200 OK\r\nContent-Length: %zu\r\n\r\n", strlen(b));
            write(c, h, hn); write(c, b, strlen(b));
            close(c);
            reboot_bootloader_now();
            continue;
        }

        int len = 0;
        if (strstr(req, "GET /status") == req) {
            char st[600] = {0};
            int sfd = open("/dev/ramos_status.txt", O_RDONLY);
            if (sfd >= 0) { ssize_t n = read(sfd, st, sizeof(st) - 1); if (n > 0) st[n] = 0; close(sfd); }
            if (!st[0]) snprintf(st, sizeof(st), "%s", status_line);
            len = snprintf(buf, 600000, "%s\n", st);
        } else {
            char dmesg[200000];
            int dn = klogctl(3, dmesg, sizeof(dmesg) - 1);
            if (dn < 0) dn = 0;
            dmesg[dn] = 0;
            len = snprintf(buf, 600000, "=== DMESG ===\n%s\n", dmesg);
            int nr = dirfd_newroot >= 0 ? dirfd_newroot : dirfd_root;
            const char *paths[] = {
                "var/log/messages", "var/log/ui/ui.LATEST", "var/log/chrome/chrome",
                "run/chromeos_startup.log", "etc/chrome_dev.conf", "etc/init/startup.conf", NULL
            };
            for (int i = 0; paths[i] && len < 580000; i++) {
                int got = read_full_at(nr, paths[i], buf + len, 600000 - len);
                if (got > 0) {
                    len += snprintf(buf + len, 600000 - len, "\n=== %s ===\n", paths[i]) + got;
                }
            }
            buf[len] = 0;
        }
        char hdr[256];
        int hn = snprintf(hdr, sizeof(hdr), "HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n", len);
        write(c, hdr, hn);
        int off = 0;
        while (off < len) {
            ssize_t w = write(c, buf + off, len - off);
            if (w <= 0) break;
            off += w;
        }
        close(c);
        _exit(0);
    }
}

int main(void) {
    umask(0);
    signal(SIGPIPE, SIG_IGN);
    signal(SIGCHLD, SIG_IGN);
    mkdir("/dev", 0755); mkdir("/proc", 0755); mkdir("/sys", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, "mode=0755,size=32m");
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("tmpfs", "/tmp", "tmpfs", 0, "mode=1777,size=4800m");
    mkdir("/mnt", 0755); mkdir("/mnt/newroot", 0755);
    efd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);
    dirfd_root = open("/", O_RDONLY | O_DIRECTORY);

    milestone("RAM OS Loader v3 START");
    setup_rndis();

    int srv = fork();
    if (srv == 0) { serve_http_loop(); _exit(0); }

    if (stream_http_to_gzinflate("10.77.0.22", 8000, "/ram-fydeos-gpt.raw.gz", "/tmp/disk.img", EXPECTED_RAW_SIZE) != 0) {
        milestone("INFLATE FAILED -> holding HTTP, no reboot");
        for (;;) sleep(3600);
    }

    char p1[64] = {0}, p36[64] = {0};
    if (setup_loop_for("/tmp/disk.img", p1, sizeof(p1), p36, sizeof(p36)) < 0) {
        milestone("LOOP FAILED -> holding HTTP");
        for (;;) sleep(3600);
    }

    int mr = mount(p36, "/mnt/newroot", "ext4", 0, "errors=continue");
    dirfd_newroot = open("/mnt/newroot", O_RDONLY | O_DIRECTORY);
    milestone("mount root %s rc=%d errno=%d", p36, mr, errno);
    if (mr != 0) {
        milestone("ROOT MOUNT FAILED errno=%d -> holding HTTP", errno);
        for (;;) sleep(3600);
    }

    /* Bind /dev /proc /sys /tmp so gadget interface and USB network remain available after pivot_root */
    mkdir("/mnt/newroot/dev", 0755);
    mount("/dev", "/mnt/newroot/dev", NULL, MS_BIND | MS_REC, NULL);
    mkdir("/mnt/newroot/dev/pts", 0755);
    mount("devpts", "/mnt/newroot/dev/pts", "devpts", 0, NULL);
    mkdir("/mnt/newroot/proc", 0755);
    mount("proc", "/mnt/newroot/proc", "proc", 0, NULL);
    mkdir("/mnt/newroot/sys", 0755);
    mount("sysfs", "/mnt/newroot/sys", "sysfs", 0, NULL);
    mkdir("/mnt/newroot/tmp", 01777);
    mount("tmpfs", "/mnt/newroot/tmp", "tmpfs", 0, "mode=1777,size=256m");
    unlink("/mnt/newroot/dev/root");
    symlink(p36, "/mnt/newroot/dev/root");

    mkdir("/mnt/newroot/mnt", 0755);
    milestone("pivot_root to /mnt/newroot next, then exec /sbin/init");
    if (syscall(SYS_pivot_root, "/mnt/newroot", "/mnt/newroot/mnt") != 0) {
        milestone("pivot_root FAILED errno=%d", errno);
        for (;;) sleep(3600);
    }
    chdir("/");
    /* Keep old root mounted at /mnt so /mnt/tmp/disk.img? loop backing file was opened before pivot_root, fd stays open in kernel! Even if we unmount /mnt, loop holds file ref and disk.img inode stays alive until unbound. So we can detach /mnt safely to free memory! */
    umount2("/mnt", MNT_DETACH);
    sync();

    char *argv[] = {"/sbin/init", NULL};
    char *envp[] = {"PATH=/sbin:/bin:/usr/sbin:/usr/bin", "HOME=/", "LANG=C", NULL};
    execve("/sbin/init", argv, envp);
    milestone("execve /sbin/init FAILED errno=%d", errno);
    for (;;) sleep(3600);
}
