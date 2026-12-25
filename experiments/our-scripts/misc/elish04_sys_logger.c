#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <net/if.h>
#include <netinet/in.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <linux/reboot.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static void config_ip(void) {
    DIR *d = opendir("/sys/class/net");
    if (!d) return;
    struct dirent *e;
    while ((e = readdir(d))) {
        if (e->d_name[0] == '.' || !strcmp(e->d_name, "lo")) continue;
        int s = socket(AF_INET, SOCK_DGRAM, 0);
        if (s < 0) continue;
        struct ifreq ifr;
        memset(&ifr, 0, sizeof(ifr));
        snprintf(ifr.ifr_name, IFNAMSIZ, "%.15s", e->d_name);
        struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
        sin->sin_family = AF_INET;
        inet_pton(AF_INET, "10.77.0.1", &sin->sin_addr);
        ioctl(s, SIOCSIFADDR, &ifr);
        ioctl(s, SIOCGIFFLAGS, &ifr);
        ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
        ioctl(s, SIOCSIFFLAGS, &ifr);
        close(s);
    }
    closedir(d);
}

static int append_file(char *out, size_t cap, size_t pos, const char *path, size_t max_tail) {
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return (int)pos;
    struct stat st;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > (off_t)max_tail)
        lseek(fd, st.st_size - (off_t)max_tail, SEEK_SET);
    int n = snprintf(out + pos, cap - pos, "\n--- FILE %s ---\n", path);
    if (n > 0) pos += n;
    ssize_t r;
    while (pos < cap - 4096 && (r = read(fd, out + pos, cap - pos - 4096)) > 0) pos += (size_t)r;
    close(fd);
    return (int)pos;
}

static void send_once(void) {
    size_t cap = 420 * 1024;
    char *buf = malloc(cap);
    if (!buf) return;
    size_t pos = 0;
    const char *tag = "ELISH_SYS_LOG_BUNDLE\n";
    memcpy(buf + pos, tag, strlen(tag));
    pos += strlen(tag);

    const char *files1[] = { "/var/log/ui/ui.LATEST", "/var/log/chrome/chrome", "/run/chromeos_startup.log", "/run/ram-state-ready", "/etc/chrome_dev.conf", NULL };
    for (int i = 0; files1[i] && pos < cap - 8192; i++)
        pos = (size_t)append_file(buf, cap, pos, files1[i], 85000);

    /* initctl list for ui job states */
    int pf[2];
    if (pipe(pf) == 0) {
        pid_t cp = fork();
        if (cp == 0) { close(pf[0]); dup2(pf[1], 1); close(pf[1]); execl("/sbin/initctl", "initctl", "list", (char *)0); _exit(127); }
        close(pf[1]);
        if (pos < cap - 40960) pos += snprintf(buf + pos, cap - pos, "\n--- INITCTL LIST ---\n");
        char tmpb[4096]; ssize_t rr;
        while (pos < cap - 100000 && (rr = read(pf[0], tmpb, sizeof(tmpb))) > 0) {
            for (ssize_t k = 0; k < rr; k++) {
                /* copy only lines containing non-waiting jobs or ui/chrome (simple filter: copy all for 8KB) */
            }
            memcpy(buf + pos, tmpb, rr < (ssize_t)(cap - pos - 100000) ? (size_t)rr : (size_t)(cap - pos - 100000));
            pos += (size_t)(rr < (ssize_t)(cap - pos - 100000) ? rr : (cap - pos - 100000));
        }
        close(pf[0]); int st; waitpid(cp, &st, 0);
    }

    /* kmsg tail only (last 70KB) */
    int kfd = open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (kfd >= 0) {
        char *kbuf = malloc(600*1024);
        size_t kpos = 0;
        char rec[2048]; ssize_t r;
        while (kbuf && kpos < 580*1024 && (r = read(kfd, rec, sizeof(rec) - 1)) > 0) {
            rec[r] = 0; char *semi = strchr(rec, ';'); const char *txt = semi ? semi + 1 : rec;
            size_t l = strlen(txt);
            if (kpos + l < 590*1024) { memcpy(kbuf + kpos, txt, l); kpos += l; }
        }
        close(kfd);
        size_t start_k = kpos > 70000 ? kpos - 70000 : 0;
        while (start_k < kpos && kbuf[start_k] != '\n') start_k++;
        size_t kl = kpos - start_k;
        if (kl > cap - pos - 8192) kl = cap - pos - 8192;
        if (kl > 0) { pos += snprintf(buf + pos, cap - pos, "\n--- KMSG TAIL ---\n"); memcpy(buf + pos, kbuf + start_k, kl); pos += kl; }
        free(kbuf);
    }

    int s = socket(AF_INET, SOCK_STREAM | SOCK_NONBLOCK, 0);
    struct sockaddr_in sa = {0};
    sa.sin_family = AF_INET; sa.sin_port = htons(9000);
    inet_pton(AF_INET, "10.77.0.22", &sa.sin_addr);
    int rc = connect(s, (struct sockaddr *)&sa, sizeof(sa));
    if (rc == 0 || errno == EINPROGRESS) {
        usleep(250000);
        char hdr[64];
        int hn = snprintf(hdr, sizeof(hdr), "POST /log HTTP/1.0\r\nContent-Length: %zu\r\n\r\n", pos);
        size_t total = pos + (size_t)hn;
        char *pkt = malloc(total);
        memcpy(pkt, hdr, hn); memcpy(pkt + hn, buf, pos); free(buf);
        size_t off = 0;
        while (off < total) {
            ssize_t w = write(s, pkt + off, total - off);
            if (w < 0) { if (errno == EAGAIN || errno == EINTR) { usleep(50000); continue; } break; }
            off += (size_t)w;
        }
        free(pkt);
        struct timeval rtv = {1, 0};
        setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &rtv, sizeof(rtv));
        char rbuf[256];
        ssize_t rn = recv(s, rbuf, sizeof(rbuf) - 1, 0);
        if (rn > 0) {
            rbuf[rn] = 0;
            if (strstr(rbuf, "REBOOT_FB")) {
                sync(); sleep(1);
                syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
            }
        }
        close(s);
        return;
    }
    close(s);
    free(buf);
}

int main(void) {
    signal(SIGPIPE, SIG_IGN);
    for (;;) {
        config_ip();
        pid_t pid = fork();
        if (pid == 0) {
            alarm(8);
            send_once();
            _exit(0);
        }
        int st = 0;
        waitpid(pid, &st, 0);
        sleep(4);
    }
}
