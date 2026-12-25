#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/input.h>
#include <linux/magic.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/auxv.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <linux/reboot.h>
#include <drm.h>

static int klog = -1;
static int mfd = -1;
static int ramroot;
static int render = -1;
static int ndev;
static struct pollfd events[64];

static void note(const char *fmt, ...) {
    char msg[480];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    for (char *p = msg; *p; ++p) if (*p < 32 || *p > 126) *p = ' ';
    char line[512];
    int n = snprintf(line, sizeof(line), "U04 %s\n", msg);
    if (n > 0) {
        if (mfd >= 0) (void)!write(mfd, line, (size_t)n);
        if (klog >= 0) {
            char kmsg[512];
            int kn = snprintf(kmsg, sizeof(kmsg), "<3>U04 %s\n", msg);
            if (kn > 0) (void)!write(klog, kmsg, (size_t)kn);
        }
        (void)!write(STDOUT_FILENO, line, (size_t)n);
    }
}

static void __attribute__((noreturn)) stop(const char *why) {
    note("STOP reason=%s errno=%d no-fallback", why, errno);
    for (;;) pause();
}

static void finish(void) {
    note("U04 DONE no-Ash auto-reboot");
    sleep(1);
    sync();
    note("U04 REBOOT bootloader");
    sleep(1);
    if (syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader") != 0)
        note("U04 REBOOT failed errno=%d", errno);
    for (;;) pause();
}

static int getstr(const char *path, char *dst, size_t cap) {
    dst[0] = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    ssize_t n = read(fd, dst, cap - 1);
    close(fd);
    if (n <= 0) return 0;
    dst[n] = 0;
    dst[strcspn(dst, "\r\n")] = 0;
    return 1;
}

static void pseudo(const char *path, const char *type) {
    if (mount(type, path, type, MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL)) stop(path);
}

static void volatile_mount(const char *path, const char *options, int devices) {
    struct statfs v;
    if (mount("tmpfs", path, "tmpfs", MS_NOSUID | MS_NOEXEC | (devices ? 0 : MS_NODEV), options) ||
        statfs(path, &v) || v.f_type != TMPFS_MAGIC) stop(path);
}

static void make_node(const char *path, int maj, int min, mode_t permissions) {
    if (mknod(path, S_IFCHR | permissions, makedev(maj, min))) stop(path);
}

static int device(const char *info, const char *node, unsigned expected, unsigned lo, unsigned hi, int rw) {
    char data[32], extra;
    unsigned maj, min;
    if (!getstr(info, data, sizeof(data)) || sscanf(data, "%u:%u%c", &maj, &min, &extra) != 2 ||
        maj != expected || min < lo || min > hi) return -1;
    make_node(node, maj, min, 0600);
    return open(node, (rw ? O_RDWR : O_RDONLY) | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
}

static void isolate(void) {
    struct statfs v;
    if (getpid() != 1 || getuid() != 0 || statfs("/", &v)) stop("not-pid1");
    ramroot = v.f_type == TMPFS_MAGIC || v.f_type == RAMFS_MAGIC;
    if (!ramroot) stop("not-ram-root");
    if (access("/proc/self/stat", F_OK)) pseudo("/proc", "proc");
    if (access("/sys/class/drm", F_OK)) pseudo("/sys", "sysfs");
    umask(0);
    volatile_mount("/dev", "mode=0755,size=4m", 1);
    make_node("/dev/kmsg", 1, 11, 0600);
    klog = open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NONBLOCK);
    mkdir("/proc", 0555);
    make_node("/dev/null", 1, 3, 0666);
    make_node("/dev/zero", 1, 5, 0666);
    make_node("/dev/random", 1, 8, 0444);
    make_node("/dev/urandom", 1, 9, 0444);
    if (mkdir("/dev/dri", 0755) || mkdir("/dev/input", 0755) || mkdir("/dev/shm", 01777)) stop("dev-dirs");
    volatile_mount("/tmp", "mode=1777,size=64m", 0);
    volatile_mount("/run", "mode=0755,size=8m", 0);
    volatile_mount("/dev/shm", "mode=1777,size=32m", 0);
    if (mkdir("/tmp/chronos", 0700) || chown("/tmp/chronos", 1000, 1000)) stop("tmp-user");
    struct stat st;
    if (stat("/", &st)) stop("root-stat");
    struct rlimit zero = {0, 0};
    if (setrlimit(RLIMIT_CORE, &zero)) stop("core-limit");
    char model[128] = {0}, compatible[128] = {0};
    struct utsname u;
    if (uname(&u) || strcmp(u.machine, "aarch64")) stop("wrong-arch");
    getstr("/sys/firmware/devicetree/base/model", model, sizeof(model));
    getstr("/sys/firmware/devicetree/base/compatible", compatible, sizeof(compatible));
    int target = !strcmp(model, "Xiaomi Mi Pad 5 Pro (CSOT)") && !strcmp(compatible, "xiaomi,elish") && !strncmp(u.release, "7.3.0-elish", 11);
    int vm = !strcmp(model, "linux,dummy-virt") && !strncmp(u.release, "7.3.0-elish", 11);
    note("BEGIN root=ram model=%s compat=%s kernel=%s target=%d vm=%d", model, compatible, u.release, target, vm);
    if (!target && !vm) stop("model-or-kernel");
    note("ISOLATED proc=ro sysfs=ro scratch=tmpfs state=not-mounted upstart=off");
}

static void graphics(void) {
    char path[200], node[96], line[128], status[24];
    for (int i = 0; i < 16; i++) {
        int id = i < 8 ? i : i + 120;
        const char *type = i < 8 ? "card" : "renderD";
        snprintf(path, sizeof(path), "/sys/class/drm/%s%d/dev", type, id);
        snprintf(node, sizeof(node), "/dev/dri/%s%d", type, id);
        int fd = device(path, node, 226, id, id, i >= 8);
        if (fd < 0) continue;
        char driver[64] = {0};
        struct drm_version v = {.name = driver, .name_len = sizeof(driver) - 1};
        int ok = ioctl(fd, DRM_IOCTL_VERSION, &v) == 0;
        note("DRM node=%s driver=%s version=%d.%d", node, ok ? driver : "unknown", v.version_major, v.version_minor);
        if (ok && i >= 8 && render < 0) render = fd;
        else close(fd);
    }
    DIR *d = opendir("/sys/class/drm");
    struct dirent *e;
    while (d && (e = readdir(d))) {
        if (strncmp(e->d_name, "card", 4) || !strchr(e->d_name, '-') || strlen(e->d_name) > 60) continue;
        snprintf(path, sizeof(path), "/sys/class/drm/%.60s/status", e->d_name);
        if (!getstr(path, status, sizeof(status))) continue;
        snprintf(path, sizeof(path), "/sys/class/drm/%.60s/modes", e->d_name);
        getstr(path, line, sizeof(line));
        note("CONNECTOR name=%.60s status=%s first_mode=%s", e->d_name, status, line);
    }
    if (d) closedir(d);
    note("FIRMWARE files_only sqe=%d gmu=%d zap=%d csot=%d",
         !access("/lib/firmware/qcom/a650_sqe.fw", R_OK), !access("/lib/firmware/qcom/a650_gmu.bin", R_OK),
         !access("/lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn", R_OK),
         !access("/lib/firmware/novatek/nt36523-csot.bin", R_OK));
}

static void inputs(void) {
    DIR *d = opendir("/sys/class/input");
    struct dirent *e;
    while (d && (e = readdir(d)) && ndev < 48) {
        if (strncmp(e->d_name, "event", 5)) continue;
        unsigned n = (unsigned)atoi(e->d_name + 5);
        char path[128], node[64], name[96] = {0};
        snprintf(path, sizeof(path), "/sys/class/input/%.60s/dev", e->d_name);
        snprintf(node, sizeof(node), "/dev/input/event%u", n);
        int fd = device(path, node, 13, 64, 1048575, 0);
        if (fd < 0) continue;
        unsigned long kinds = 0;
        if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0 || ioctl(fd, EVIOCGBIT(0, sizeof(kinds)), &kinds) < 0) {
            close(fd);
            continue;
        }
        note("INPUT event%u name=%.70s abs=%d key=%d", n, name, !!(kinds & (1UL << EV_ABS)), !!(kinds & (1UL << EV_KEY)));
        events[ndev++] = (struct pollfd){.fd = fd, .events = POLLIN};
    }
    if (d) closedir(d);
    note("INPUT SUMMARY nodes=%d", ndev);
}

static void run_child(const char *label, const char *path, const char *arg, int gpu, int wait_s) {
    int fds[2];
    if (pipe2(fds, O_CLOEXEC)) stop("pipe");
    pid_t pid = fork();
    if (pid < 0) stop("fork");
    if (!pid) {
        int null = open("/dev/null", O_RDWR);
        if (null < 0 || dup2(null, 0) < 0 || dup2(fds[1], 1) < 0 || dup2(fds[1], 2) < 0) _exit(125);
        if (gpu && render >= 0 && dup2(render, 3) < 0) _exit(125);
        if (close_range(gpu && render >= 0 ? 4 : 3, ~0u, 0)) _exit(125);
        if (setgroups(0, NULL) || setgid(1000) || setuid(1000) || prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || chdir("/tmp/chronos")) _exit(125);
        char *env[] = {"HOME=/tmp/chronos", "TMPDIR=/tmp/chronos", "PATH=/usr/bin:/bin", "LC_ALL=C", "LD_BIND_NOW=1",
                       "LD_LIBRARY_PATH=/lib64:/usr/lib64", NULL};
        char *args[] = {(char *)path, (char *)arg, NULL};
        execve(path, args, env);
        _exit(126);
    }
    close(fds[1]);
    int status = 0, timed = 0;
    for (int i = 0; i < wait_s * 10; ++i) {
        pid_t got = waitpid(pid, &status, WNOHANG);
        if (got == pid) break;
        if (got < 0 && errno != EINTR) stop("wait");
        usleep(100000);
        if (i == wait_s * 10 - 1) { kill(pid, SIGKILL); timed = 1; }
    }
    char out[2048] = {0};
    if (fcntl(fds[0], F_SETFL, O_NONBLOCK) < 0) stop("nonblock");
    ssize_t got = read(fds[0], out, sizeof(out) - 1);
    close(fds[0]);
    note("%s BEGIN", label);
    if (got > 0) {
        char *save = NULL;
        for (char *p = strtok_r(out, "\n", &save); p; p = strtok_r(NULL, "\n", &save)) {
            char clean[400];
            snprintf(clean, sizeof(clean), "%s", p);
            for (char *q = clean; *q; ++q) if (*q < 32 || *q > 126) *q = ' ';
            note("%s OUT %s", label, clean);
        }
    }
    note("EXIT probe=%s status=%d signal=%d timed=%d", label,
         WIFEXITED(status) ? WEXITSTATUS(status) : -1, WIFSIGNALED(status) ? WTERMSIG(status) : 0, timed);
}

static void scan_kmsg(const char *tag) {
    int fd = open("/dev/kmsg", O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) { note("KMSG open failed errno=%d", errno); return; }
    const char *keys[] = {"adreno", "gpu", "a650", "gmu", "zap", "drm", "msm", "mali", "kgsl", "freedreno",
                          "error", "fail", "warn", NULL};
    char buf[1024], ring[56][192];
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
        for (int i = 0; keys[i]; ++i) if (strstr(lower, keys[i])) { hit = 1; break; }
        if (!hit) continue;
        if (strstr(lower, "of: reserved mem:") || strstr(lower, "audit:") || strstr(lower, "fixed dependency cycle") ||
            strstr(lower, "arm-smmu") || strstr(lower, "iommu") || strstr(lower, "supply ") ||
            strstr(lower, "regulator") || strstr(lower, "sync_state") || strstr(lower, "deferred probe") ||
            strstr(lower, "pmic")) continue;
        if (strstr(lower, tag)) continue;
        matched++;
        snprintf(ring[ring_pos], sizeof(ring[0]), "%.170s", msg);
        for (char *q = ring[ring_pos]; *q; ++q) if (*q < 32 || *q > 126) *q = ' ';
        ring_pos = (ring_pos + 1) % 56;
        if (ring_len < 56) ring_len++;
    }
    close(fd);
    note("KMSG %s records=%u matched=%u kept=%u", tag, count, matched, ring_len);
    unsigned start = (ring_pos + 56 - ring_len) % 56;
    for (unsigned i = 0; i < ring_len; ++i) note("KMSG %s %s", tag, ring[(start + i) % 56]);
}

int main(void) {
    mkdir("/proc", 0555);
    mount("proc", "/proc", "proc", MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL);
    mfd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);
    isolate();
    note("NO-ASH DIAGNOSTIC BEGIN");
    graphics();
    inputs();
    scan_kmsg("pre");
    run_child("LIBS", "/sbin/elish04-check", "libs", 0, 30);
    if (render >= 0) run_child("EGL", "/sbin/elish04-check", "gpu", 1, 45);
    else note("EGL no-render-node");
    scan_kmsg("postegl");
    run_child("CHROMEVER", "/opt/google/chrome/chrome", "--version", 0, 30);
    scan_kmsg("postchrome");
    unsigned seen = 0;
    for (int i = 0; i < 60 && seen != 7; ++i) {
        int ready = poll(events, ndev, 100);
        if (ready <= 0) continue;
        for (int j = 0; j < ndev; ++j) if (events[j].revents & POLLIN) {
            struct input_event ev;
            for (int k = 0; k < 64 && read(events[j].fd, &ev, sizeof(ev)) == sizeof(ev); ++k) {
                unsigned bit = ev.type == EV_KEY ? (ev.code >= BTN_MISC ? 4 : 1) : ev.type == EV_ABS ? 2 : 0;
                if (bit && !(seen & bit)) { seen |= bit; note("ACTIVITY kind=%s", bit == 1 ? "key" : bit == 2 ? "absolute" : "button"); }
            }
        }
    }
    for (int j = 0; j < ndev; ++j) close(events[j].fd);
    if (render >= 0) close(render);
    note("READY classes=%u no-real-state no-Ash", seen);
    finish();
}
