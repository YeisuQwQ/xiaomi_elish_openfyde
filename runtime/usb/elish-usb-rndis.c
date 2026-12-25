#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <net/if.h>
#include <linux/reboot.h>
#include <time.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static int mfd = -1;

static void note(const char *fmt, ...) {
    char msg[384];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    char line[420];
    int n = snprintf(line, sizeof(line), "UNET %s\n", msg);
    if (mfd >= 0 && n > 0) (void)!write(mfd, line, n);
    (void)!write(1, line, n);
}

static int wstr(const char *path, const char *val) {
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0) return -errno;
    ssize_t n = write(fd, val, strlen(val));
    close(fd);
    return n < 0 ? -errno : 0;
}

static void link_dir(const char *target, const char *where) {
    int fd = symlink(target, where);
    note("symlink %s -> %s rc=%d errno=%d", where, target, fd, errno);
}

static void config_net(const char *ifname, const char *ip) {
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s < 0) { note("socket failed errno=%d", errno); return; }
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr));
    snprintf(ifr.ifr_name, IFNAMSIZ, "%s", ifname);
    struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
    sin->sin_family = AF_INET;
    inet_pton(AF_INET, ip, &sin->sin_addr);
    if (ioctl(s, SIOCSIFADDR, &ifr)) note("SIOCSIFADDR failed errno=%d", errno);
    ioctl(s, SIOCGIFFLAGS, &ifr);
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    if (ioctl(s, SIOCSIFFLAGS, &ifr)) note("SIOCSIFFLAGS failed errno=%d", errno);
    close(s);
    char cmd[256];
    snprintf(cmd, sizeof(cmd), "ip link set %s up 2>/dev/null", ifname);
    system(cmd);
}

static void http_serve_once(int port, int max_sec) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in addr = {0};
    addr.sin_family = AF_INET;
    addr.sin_port = htons(port);
    addr.sin_addr.s_addr = INADDR_ANY;
    if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) || listen(fd, 4)) {
        note("HTTP bind failed errno=%d", errno);
        close(fd);
        return;
    }
    note("HTTP listening port=%d", port);
    time_t end = time(NULL) + max_sec;
    int served = 0;
    while (time(NULL) < end) {
        fd_set rf;
        FD_ZERO(&rf); FD_SET(fd, &rf);
        struct timeval tv = {1, 0};
        if (select(fd + 1, &rf, NULL, NULL, &tv) <= 0) continue;
        int c = accept(fd, NULL, NULL);
        if (c < 0) continue;
        char req[1024] = {0};
        recv(c, req, sizeof(req) - 1, 0);
        const char *body = "ELISH_USBNET_OK\n";
        char hdr[256];
        int hn = snprintf(hdr, sizeof(hdr), "HTTP/1.0 200 OK\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n", strlen(body));
        write(c, hdr, hn);
        write(c, body, strlen(body));
        close(c);
        served++;
        note("HTTP served #%d", served);
    }
    close(fd);
    note("HTTP window done served=%d", served);
}

int main(void) {
    note("BEGIN usb RNDIS network probe pid=%d", getpid());
    mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    mfd = open("/proc/e04mark", O_WRONLY);
    if (mfd < 0) note("e04mark open failed errno=%d", errno);
    mkdir("/sys/kernel/config", 0755);
    int rc = mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    note("configfs mount rc=%d errno=%d", rc, errno);

    const char *g = "/sys/kernel/config/usb_gadget/elishnet";
    mkdir(g, 0777);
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
    errno = 0;
    int fm = mkdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", 0777);
    note("RNDIS func mkdir=%d errno=%d", fm, errno);
    int sl = symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    note("RNDIS link=%d errno=%d", sl, errno);
    note("use rc=%d", wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1"));
    note("vendor rc=%d", wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd"));
    note("sign rc=%d", wstr("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100"));
    DIR *od = opendir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    if (od) {
        struct dirent *oe;
        while ((oe = readdir(od))) {
            if (oe->d_name[0] == '.') continue;
            char ip[256], cp[280];
            snprintf(ip, sizeof(ip), "/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/%s/compatible_id", oe->d_name);
            snprintf(cp, sizeof(cp), "/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/%s/sub_compatible_id", oe->d_name);
            note("os_desc %s set compat=%d", oe->d_name, wstr(ip, "RNDIS"));
            note("sub=%d", wstr(cp, "5162001"));
        }
        closedir(od);
    }
    note("link c.1 abs rc=%d errno=%d", symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1"), errno);
    note("bind UDC rc=%d", wstr("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb"));
    sleep(3);
    DIR *nd = opendir("/sys/class/net");
    if (nd) {
        struct dirent *e;
        while ((e = readdir(nd))) {
            if (e->d_name[0] == '.' || !strcmp(e->d_name, "lo")) continue;
            note("netdev %s", e->d_name);
            config_net(e->d_name, "10.77.0.1");
        }
        closedir(nd);
    }
    http_serve_once(8080, 45);
    note("DONE -> reboot bootloader");
    sync();
    sleep(1);
    if (syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader"))
        note("reboot syscall failed errno=%d", errno);
    for (;;) pause();
}
