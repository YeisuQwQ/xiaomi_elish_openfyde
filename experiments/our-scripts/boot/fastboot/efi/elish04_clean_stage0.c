#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/vfs.h>
#include <linux/reboot.h>
#include <unistd.h>

static int mfd = -1;
static int kmsg = -1;

static void clean(char *s) {
    for (char *p = s; *p; ++p) {
        unsigned char c = (unsigned char)*p;
        if (c == '\r' || c == '\n') *p = 0;
        else if (c < 32 || c > 126) *p = ' ';
    }
}

static int text(const char *path, char *out, size_t cap) {
    out[0] = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    ssize_t n = read(fd, out, cap - 1);
    close(fd);
    if (n <= 0) return 0;
    out[n] = 0;
    clean(out);
    return 1;
}

static void report(const char *fmt, ...) {
    char line[512];
    va_list args;
    va_start(args, fmt);
    vsnprintf(line, sizeof(line), fmt, args);
    va_end(args);
    clean(line);
    size_t n = strlen(line);
    if (n > 480) n = 480;
    char buf[496];
    memcpy(buf, line, n);
    memcpy(buf + n, "\n", 2);
    if (mfd >= 0) (void)!write(mfd, buf, n + 1);
    if (kmsg >= 0) {
        char kbuf[512];
        int kn = snprintf(kbuf, sizeof(kbuf), "<3>%s\n", line);
        if (kn > 0) (void)!write(kmsg, kbuf, (size_t)kn);
    }
    (void)!write(STDOUT_FILENO, buf, n + 1);
}

static int decimal_suffix(const char *name, const char *prefix) {
    size_t n = strlen(prefix);
    if (strncmp(name, prefix, n) || !name[n]) return 0;
    for (const unsigned char *p = (const unsigned char *)name + n; *p; ++p)
        if (!isdigit(*p)) return 0;
    return 1;
}

static void scan_drm(void) {
    DIR *dir = opendir("/sys/class/drm");
    if (!dir) { report("DRM unavailable errno=%d", errno); return; }
    struct dirent *entry;
    char path[160], val[128], drv[128], modes[128];
    unsigned cards = 0, connectors = 0;
    while ((entry = readdir(dir))) {
        const char *n = entry->d_name;
        if (decimal_suffix(n, "card") || decimal_suffix(n, "renderD")) {
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/dev", n);
            if (!text(path, val, sizeof(val))) continue;
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/device/driver", n);
            ssize_t len = readlink(path, drv, sizeof(drv) - 1);
            if (len > 0) {
                drv[len] = 0;
                char *slash = strrchr(drv, '/');
                char *base = slash ? slash + 1 : drv;
                report("DRM %s dev=%s driver=%s", n, val, base);
            } else {
                report("DRM %s dev=%s driver=unbound", n, val);
            }
            cards++;
        } else if (!strncmp(n, "card", 4) && strchr(n, '-') && connectors < 8) {
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/status", n);
            if (!text(path, val, sizeof(val))) continue;
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/modes", n);
            text(path, modes, sizeof(modes));
            report("CONNECTOR %s status=%s mode=%s", n, val, modes);
            connectors++;
        }
    }
    closedir(dir);
    report("DRM SUMMARY entries=%u connectors=%u", cards, connectors);
}

static void scan_input(void) {
    DIR *dir = opendir("/sys/class/input");
    unsigned count = 0;
    if (dir) {
        struct dirent *entry;
        char path[160], name[96];
        while ((entry = readdir(dir)) && count < 32) {
            if (!decimal_suffix(entry->d_name, "event")) continue;
            snprintf(path, sizeof(path), "/sys/class/input/%.48s/device/name", entry->d_name);
            if (text(path, name, sizeof(name))) { report("INPUT %.48s name=%s", entry->d_name, name); count++; }
        }
        closedir(dir);
    }
    report("INPUT SUMMARY nodes=%u", count);
}

static void scan_mem(void) {
    int fd = open("/proc/iomem", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    char chunk[8192], all[131072], line[192];
    size_t total = 0;
    for (;;) {
        ssize_t n = read(fd, chunk, sizeof(chunk));
        if (n <= 0 || total >= sizeof(all) - sizeof(chunk) - 1) break;
        memcpy(all + total, chunk, (size_t)n);
        total += (size_t)n;
    }
    close(fd);
    if (!total) return;
    all[total] = 0;
    unsigned count = 0;
    char *save = NULL;
    for (char *p = strtok_r(all, "\n", &save); p && count < 40; p = strtok_r(NULL, "\n", &save)) {
        if (strstr(p, "System RAM")) {
            snprintf(line, sizeof(line), "RAMMAP %s", p);
            clean(line);
            report("%s", line);
            count++;
        }
    }
    report("RAMMAP SUMMARY lines=%u", count);
}

static void scan_kmsg(void) {
    int fd = open("/dev/kmsg", O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) { report("KMSG open failed errno=%d", errno); return; }
    const char *keys[] = {"adreno", "gpu", "a650", "gmu", "zap", "drm", "msm_dpu", "msm_gpu", "dsi", "pll",
                          "panel", "dpu", "novatek", "nvtc", "touch", "error", "fail", NULL};
    char buf[1024], ring[48][192];
    unsigned count = 0, matched = 0, ring_pos = 0, ring_len = 0;
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf) - 1);
        if (n <= 0) break;
        buf[n] = 0;
        count++;
        const char *msg = strchr(buf, ';');
        msg = msg ? msg + 1 : buf;
        char lower[1024];
        size_t l = strlen(msg);
        if (l >= sizeof(lower)) l = sizeof(lower) - 1;
        for (size_t i = 0; i < l; ++i) lower[i] = (char)(msg[i] >= 'A' && msg[i] <= 'Z' ? msg[i] + 32 : msg[i]);
        lower[l] = 0;
        int hit = 0;
        for (int i = 0; keys[i]; ++i) {
            if (strstr(lower, keys[i])) { hit = 1; break; }
        }
        if (!hit) continue;
        if (strstr(lower, "of: reserved mem:") || strstr(lower, "audit:") ||
            strstr(lower, "fixed dependency cycle") || strstr(lower, "arm-smmu") ||
            strstr(lower, "iommu group") || strstr(lower, "regulator") ||
            strstr(lower, "supply ") || strstr(lower, "sync_state") ||
            strstr(lower, "deferred probe") || strstr(lower, "qcom-rpmh") ||
            strstr(lower, "pmic-spmi") || strstr(lower, "pmic_arb")) continue;
        matched++;
        snprintf(ring[ring_pos], sizeof(ring[0]), "DMESG %.170s", msg);
        clean(ring[ring_pos]);
        ring_pos = (ring_pos + 1) % 48;
        if (ring_len < 48) ring_len++;
    }
    close(fd);
    report("KMSG SUMMARY records=%u matched=%u kept_last=%u", count, matched, ring_len);
    unsigned start = (ring_pos + 48 - ring_len) % 48;
    for (unsigned i = 0; i < ring_len; ++i) report("%s", ring[(start + i) % 48]);
}

static void halt(void) {
    for (;;) pause();
}

int main(void) {
    struct statfs fs;
    umask(0);
    kmsg = open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NONBLOCK);
    if (getpid() != 1 || statfs("/", &fs)) halt();
    if (fs.f_type != TMPFS_MAGIC && fs.f_type != RAMFS_MAGIC) halt();
    mkdir("/proc", 0555);
    mkdir("/sys", 0555);
    if (mount("proc", "/proc", "proc", MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL) ||
        mount("sysfs", "/sys", "sysfs", MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL)) {
        halt();
    }
    mfd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);

    char model[128] = {0}, compat[128] = {0}, board[32] = {0}, host[160];
    text("/sys/firmware/devicetree/base/model", model, sizeof(model));
    text("/sys/firmware/devicetree/base/compatible", compat, sizeof(compat));
    int fd = open("/sys/firmware/devicetree/base/qcom,board-id", O_RDONLY | O_CLOEXEC);
    unsigned int bid0 = 0;
    if (fd >= 0) { ssize_t r = read(fd, board, 4); close(fd); if (r == 4) { unsigned char u[4]; memcpy(u, board, 4); bid0 = ((unsigned)u[0]<<24)|((unsigned)u[1]<<16)|((unsigned)u[2]<<8)|u[3]; } }
    snprintf(host, sizeof(host), "%s", model[0] ? model : "unknown");
    struct utsname u;
    uname(&u);

    report("E04 PID1 BEGIN root=ram model=%s board_id=0x%x kernel=%s compat=%s", host, bid0, u.release, compat);
    scan_mem();
    for (unsigned i = 0; i < 15 && access("/sys/class/drm/card0/dev", R_OK); ++i) sleep(1);
    scan_drm();
    scan_input();
    report("E04 FIRMWARE sqe=%d gmu=%d zap=%d csot=%d",
           !access("/lib/firmware/qcom/a650_sqe.fw", R_OK),
           !access("/lib/firmware/qcom/a650_gmu.bin", R_OK),
           !access("/lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn", R_OK),
           !access("/lib/firmware/novatek/nt36523-csot.bin", R_OK));
    scan_kmsg();
    report("E04 PID1 COMPLETE root_is_ram=1 no_block_mounts no_ash");

    mkdir("/dev/dri", 0755);
    mkdir("/dev/input", 0755);
    char devno[64], node[64];
    if (text("/sys/class/drm/renderD128/dev", devno, sizeof(devno))) {
        unsigned maj = 0, min = 0;
        if (sscanf(devno, "%u:%u", &maj, &min) == 2) {
            snprintf(node, sizeof(node), "/dev/dri/renderD128");
            if (mknod(node, S_IFCHR | 0600, makedev(maj, min))) {
                report("E04 DRM OPEN renderD128 mknod failed errno=%d", errno);
            } else {
                int rfd = open(node, O_RDWR | O_CLOEXEC);
                if (rfd < 0) report("E04 DRM OPEN renderD128 failed errno=%d", errno);
                else report("E04 DRM OPEN renderD128 ok fd=%d", rfd);
                sleep(3);
                if (rfd >= 0) close(rfd);
            }
        } else {
            report("E04 DRM OPEN bad dev string=%s", devno);
        }
    } else {
        report("E04 DRM OPEN sysfs renderD128 dev unavailable errno=%d", errno);
    }
    scan_kmsg();
    report("E04 GPU PROBE DONE");
    report("E04 REBOOT bootloader attempt");
    sleep(2);
    sync();
    if (syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
                LINUX_REBOOT_CMD_RESTART2, "bootloader") != 0)
        report("E04 REBOOT failed errno=%d", errno);
    halt();
}
