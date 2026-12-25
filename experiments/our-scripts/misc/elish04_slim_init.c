#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/reboot.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#include <drm.h>

static int klog = -1;
static int mfd = -1;

static void note(const char *fmt, ...) {
    char msg[480], line[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    for (char *p = msg; *p; ++p) if (*p < 32 || *p > 126) *p = ' ';
    int n = snprintf(line, sizeof(line), "S04 %s\n", msg);
    if (n <= 0) return;
    if (mfd >= 0) (void)!write(mfd, line, (size_t)n);
    if (klog >= 0) {
        char kb[560];
        int kn = snprintf(kb, sizeof(kb), "<3>S04 %s\n", msg);
        if (kn > 0) (void)!write(klog, kb, (size_t)kn);
    }
    (void)!write(1, line, (size_t)n);
}

static int getstr(const char *path, char *dst, size_t cap) {
    dst[0] = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    ssize_t n = read(fd, dst, cap - 1);
    close(fd);
    if (n <= 0) return 0;
    dst[n] = 0;
    dst[strcspn(dst, "\r\n")] = 0;
    return 1;
}

static void finish(void) {
    note("REBOOT bootloader");
    sleep(1);
    sync();
    if (syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader") != 0)
        note("REBOOT failed errno=%d", errno);
    note("REBOOT returned; no panic; staying");
    for (;;) pause();
}

static void scan_kmsg(void) {
    int fd = open("/dev/kmsg", O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return;
    char buf[1024], ring[48][192];
    unsigned cnt = 0, hit = 0, pos = 0, len = 0;
    const char *keys[] = {"adreno", "gpu", "a650", "gmu", "zap", "drm", "msm", "kgsl", "freedreno", "error", "fail", NULL};
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf) - 1);
        if (n <= 0) break;
        buf[n] = 0;
        cnt++;
        const char *msg = strchr(buf, ';');
        msg = msg ? msg + 1 : buf;
        char low[1024];
        size_t l = strlen(msg);
        if (l >= sizeof(low)) l = sizeof(low) - 1;
        for (size_t i = 0; i < l; ++i) low[i] = (char)(msg[i] >= 'A' && msg[i] <= 'Z' ? msg[i] + 32 : msg[i]);
        low[l] = 0;
        int yes = 0;
        for (int i = 0; keys[i]; ++i) if (strstr(low, keys[i])) { yes = 1; break; }
        if (!yes) continue;
        if (strstr(low, "of: reserved") || strstr(low, "iommu") || strstr(low, "arm-smmu") || strstr(low, "fixed dependency") ||
            strstr(low, "supply ") || strstr(low, "regulator") || strstr(low, "deferred probe") || strstr(low, "sync_state") ||
            strstr(low, "pmic") || strstr(low, "s04 ")) continue;
        hit++;
        snprintf(ring[pos], sizeof(ring[0]), "%.170s", msg);
        for (char *q = ring[pos]; *q; ++q) if (*q < 32 || *q > 126) *q = ' ';
        pos = (pos + 1) % 48;
        if (len < 48) len++;
    }
    close(fd);
    note("KMSG records=%u matched=%u kept=%u", cnt, hit, len);
    unsigned start = (pos + 48 - len) % 48;
    for (unsigned i = 0; i < len; ++i) note("KMSG %s", ring[(start + i) % 48]);
}

static void run_probe(int render, const char *prog, const char *label, int timeout_s, size_t cap) {
    int fds[2];
    if (pipe(fds)) { note("%s PIPE failed", label); return; }
    pid_t pid = fork();
    if (pid < 0) { note("%s FORK failed", label); return; }
    if (!pid) {
        int null = open("/dev/null", O_RDWR);
        if (null < 0 || dup2(null, 0) < 0 || dup2(fds[1], 1) < 0 || dup2(fds[1], 2) < 0) _exit(125);
        if (render >= 0 && dup2(render, 3) < 0) _exit(125);
        if (close_range(render >= 0 ? 4 : 3, ~0u, 0)) _exit(125);
        if (setgroups(0, NULL) || setgid(1000) || setuid(1000) || prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || chdir("/tmp")) _exit(125);
        char *env[] = {"HOME=/tmp", "TMPDIR=/tmp", "PATH=/usr/bin:/bin", "LC_ALL=C", "LD_BIND_NOW=1",
                       "LD_LIBRARY_PATH=/lib64:/usr/lib64", "GBM_BACKENDS_PATH=/usr/local/lib/gbm",
                       "MESA_LOADER_DRIVER_OVERRIDE=msm", "LIBGL_DEBUG=verbose", "MESA_DEBUG=1" , NULL};
        char *args[] = {(char *)prog, "gpu", NULL};
        execve(prog, args, env);
        _exit(126);
    }
    close(fds[1]);
    int status = 0, timed = 0;
    int loops = timeout_s * 10;
    for (int i = 0; i < loops; ++i) {
        pid_t got = waitpid(pid, &status, WNOHANG);
        if (got == pid) break;
        if (got < 0 && errno != EINTR) break;
        usleep(100000);
        if (i == loops - 1) { kill(pid, SIGKILL); timed = 1; }
    }
    fcntl(fds[0], F_SETFL, O_NONBLOCK);
    char *out = calloc(1, cap + 1);
    ssize_t got = out ? read(fds[0], out, cap) : -1;
    close(fds[0]);
    note("%s exited=%d status=%d signal=%d timed=%d bytes=%zd", label, WIFEXITED(status), WIFEXITED(status) ? WEXITSTATUS(status) : -1,
         WIFSIGNALED(status) ? WTERMSIG(status) : 0, timed, got);
    if (got > 0 && out) {
        char *save = NULL;
        for (char *p = strtok_r(out, "\n", &save); p; p = strtok_r(NULL, "\n", &save)) {
            char clean[300];
            snprintf(clean, sizeof(clean), "%.230s", p);
            for (char *q = clean; *q; ++q) if (*q < 32 || *q > 126) *q = ' ';
            note("%s OUT %s", label, clean);
        }
    }
    free(out);
}

static void run_check(int render) {
    run_probe(render, "/sbin/probe", "CHECK", 60, 8192);
    run_probe(render, "/sbin/render", "RENDER", 90, 16384);
}

int main(void) {
    mkdir("/proc", 0555);
    mount("proc", "/proc", "proc", MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL);
    int ofd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);
    mfd = ofd;
    mkdir("/sys", 0555);
    mount("sysfs", "/sys", "sysfs", MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL);
    mkdir("/dev", 0755);
    mount("tmpfs", "/dev", "tmpfs", MS_NOSUID, "mode=0755,size=4m");
    mknod("/dev/kmsg", S_IFCHR | 0600, makedev(1, 11));
    klog = open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NONBLOCK);
    mknod("/dev/null", S_IFCHR | 0666, makedev(1, 3));
    mknod("/dev/zero", S_IFCHR | 0666, makedev(1, 5));
    mkdir("/dev/dri", 0755);
    mkdir("/tmp", 0777);
    note("BEGIN slim GPU/EGL probe pid=%d uid=%d mfd=%d klog=%d", getpid(), getuid(), mfd, klog);
    struct statfs sf;
    if (!statfs("/", &sf)) note("ROOT fs_type=0x%lx ram=%d", (unsigned long)sf.f_type,
                               sf.f_type == 0x858458f6UL || sf.f_type == 0x01021994UL);
    char model[128] = {0}, compat[128] = {0}, rel[128] = {0};
    getstr("/sys/firmware/devicetree/base/model", model, sizeof(model));
    getstr("/sys/firmware/devicetree/base/compatible", compat, sizeof(compat));
    struct utsname u;
    if (!uname(&u)) snprintf(rel, sizeof(rel), "%s", u.release);
    note("SYSTEM model=%s compat=%s kernel=%s", model, compat, rel);
    char dev[32], node[64];
    int render = -1;
    for (int i = 0; i < 16; ++i) {
        const char *kind = i < 8 ? "card" : "renderD";
        int id = i < 8 ? i : i + 120;
        char path[128];
        snprintf(path, sizeof(path), "/sys/class/drm/%s%d/dev", kind, id);
        if (!getstr(path, dev, sizeof(dev))) continue;
        unsigned maj = 0, min = 0;
        if (sscanf(dev, "%u:%u", &maj, &min) != 2) continue;
        snprintf(node, sizeof(node), "/dev/dri/%s%d", kind, id);
        mknod(node, S_IFCHR | 0600, makedev(maj, min));
        int fd = open(node, O_RDWR | O_CLOEXEC);
        if (fd < 0) continue;
        char name[64] = {0};
        struct drm_version v = {.name = name, .name_len = sizeof(name) - 1};
        if (ioctl(fd, DRM_IOCTL_VERSION, &v) == 0) note("DRM %s driver=%s version=%d.%d", node, name, v.version_major, v.version_minor);
        if (i >= 8 && render < 0) render = fd;
        else close(fd);
    }
    if (render < 0) note("NO RENDER NODE");
    scan_kmsg();
    if (render >= 0) {
        run_check(render);
        scan_kmsg();
        close(render);
    }
    note("DONE");
    finish();
}
