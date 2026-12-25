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
#include <sys/vfs.h>
#include <time.h>
#include <unistd.h>

static int kmsg = -1;

static void note(const char *format, ...) {
    static struct timespec next;
    char line[256];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    for (char *p = line; *p; ++p)
        if ((unsigned char)*p < 32 || (unsigned char)*p > 126) *p = ' ';
    if (next.tv_sec || next.tv_nsec)
        while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR) {}
    if (clock_gettime(CLOCK_MONOTONIC, &next) == 0) {
        next.tv_nsec += 600000000;
        if (next.tv_nsec >= 1000000000) { ++next.tv_sec; next.tv_nsec -= 1000000000; }
    }
    if (kmsg < 0 || dprintf(kmsg, "<3>ELISH04-CABLE %s\n", line) < 0)
        dprintf(STDOUT_FILENO, "ELISH04-CABLE %s\n", line);
}

static void __attribute__((noreturn)) stop(const char *reason) {
    note("STOP %s; no fallback", reason);
    for (;;) pause();
}

static int text(const char *name, char *out, size_t cap) {
    out[0] = 0;
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    ssize_t n = read(fd, out, cap - 1);
    close(fd);
    if (n <= 0) return 0;
    out[n] = 0;
    out[strcspn(out, "\r\n")] = 0;
    return 1;
}

static int decimal_suffix(const char *name, const char *prefix) {
    size_t n = strlen(prefix);
    if (strncmp(name, prefix, n) || !name[n]) return 0;
    for (const unsigned char *p = (const unsigned char *)name + n; *p; ++p)
        if (!isdigit(*p)) return 0;
    return 1;
}

static unsigned scan_graphics(void) {
    DIR *dir = opendir("/sys/class/drm");
    if (!dir) return 0;
    char path[128], a[64], b[64];
    unsigned count = 0;
    struct dirent *entry;
    while ((entry = readdir(dir)) && count < 16) {
        const char *n = entry->d_name;
        if (decimal_suffix(n, "card") || decimal_suffix(n, "renderD")) {
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/dev", n);
            if (text(path, a, sizeof(a))) { note("DRM name=%.48s dev=%s", n, a); ++count; }
        } else if (!strncmp(n, "card", 4) && strchr(n, '-')) {
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/status", n);
            if (!text(path, a, sizeof(a))) continue;
            snprintf(path, sizeof(path), "/sys/class/drm/%.48s/modes", n);
            text(path, b, sizeof(b));
            note("CONNECTOR name=%.48s status=%s first_mode=%s", n, a, b);
            ++count;
        }
    }
    closedir(dir);
    return count;
}

static unsigned scan_inputs(void) {
    DIR *dir = opendir("/sys/class/input");
    if (!dir) return 0;
    char path[128], name[80];
    unsigned count = 0;
    struct dirent *entry;
    while ((entry = readdir(dir)) && count < 16) {
        if (!decimal_suffix(entry->d_name, "event")) continue;
        snprintf(path, sizeof(path), "/sys/class/input/%.48s/device/name", entry->d_name);
        if (text(path, name, sizeof(name))) { note("INPUT %.48s %s", entry->d_name, name); ++count; }
    }
    closedir(dir);
    return count;
}

int main(void) {
    struct statfs fs;
    char model[96];
    kmsg = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (getpid() != 1 || statfs("/", &fs) || (fs.f_type != RAMFS_MAGIC && fs.f_type != TMPFS_MAGIC)) stop("not RAM root");
    const unsigned long flags = MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC;
    if (mount("proc", "/proc", "proc", flags, NULL) || mount("sysfs", "/sys", "sysfs", flags, NULL)) stop("read-only proc/sysfs mount");
    if (!text("/sys/firmware/devicetree/base/model", model, sizeof(model))) stop("model unavailable");
    if (strcmp(model, "Xiaomi Mi Pad 5 Pro (CSOT)") && strcmp(model, "linux,dummy-virt")) stop("unexpected model");
    note("BEGIN ram-only model=%s; no block mounts or ChromeOS services", model);
    for (unsigned i = 0; i < 12 && access("/sys/class/drm/card0/dev", R_OK); ++i) sleep(1);
    unsigned graphics = scan_graphics();
    unsigned inputs = scan_inputs();
    note("COMPLETE drm_entries=%u input_nodes=%u; no Ash; waiting", graphics, inputs);
    for (;;) pause();
}
