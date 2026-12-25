
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysmacros.h>
#include <unistd.h>

static void record(const char *fmt, ...) {
    char msg[320], b[400];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    int n = snprintf(b, sizeof(b), "E04 ROOTCANARY %s %s\n", CANARY, msg);
    if (n < 1 || (size_t)n >= sizeof(b)) return;
    int fd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);
    if (fd >= 0) { write(fd, b, n); close(fd); }
    fd = open("/dev/console", O_WRONLY | O_NOCTTY | O_CLOEXEC);
    if (fd >= 0) { write(fd, b, n); close(fd); }
}

static ssize_t read_file(const char *name, char *b, size_t sz) {
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return -1;
    ssize_t n = read(fd, b, sz - 1);
    close(fd);
    if (n >= 0) b[n] = 0;
    return n;
}

static _Noreturn void back(void) {
    record("RETURN_BOOTLOADER");
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
    record("REBOOT_RETURN errno=%d", errno);
    for (;;) pause();
}

static _Noreturn void fail(const char *phase) {
    record("FAIL phase=%s errno=%d", phase, errno);
    back();
}

static void load(const char *name) {
    int fd = open(name, O_RDONLY | O_CLOEXEC);
    if (fd < 0) fail(name);
    if (syscall(SYS_finit_module, fd, "", 0) != 0) fail(name);
    close(fd);
}

static void verify_directory(const char *p) {
    struct stat s;
    if (lstat(p, &s) != 0 || !S_ISDIR(s.st_mode)) fail(p);
}

static void node(const char *p, unsigned major, unsigned minor, mode_t mode) {
    if (mknod(p, S_IFCHR | mode, makedev(major, minor)) != 0) fail(p);
}

static _Noreturn void observe(void) {
    char line[1000];
    for (unsigned i = 0; i < 144; ++i) {
        if (read_file("/check/run/pid1-ready", line, sizeof(line)) > 0 && !strcmp(line, "startup-event:init.upstart\n")) {
            struct stat root, block, exe, expected;
            if (stat("/proc/1/root", &root) || stat("/dev/sda36", &block) || stat("/proc/1/exe", &exe) || stat("/check/sbin/init.upstart", &expected)) fail("observer-stat");
            if (!S_ISBLK(block.st_mode) || root.st_dev != block.st_rdev || root.st_dev != expected.st_dev || exe.st_dev != expected.st_dev || exe.st_ino != expected.st_ino) fail("observer-identity");
            record("DISK_PID1_STARTUP_OK sda36 dev=%u:%u exe=init.upstart StartupEvent=1", major(root.st_dev), minor(root.st_dev));
            usleep(250000);
            back();
        }
        usleep(250000);
    }
    if (read_file("/check/run/upstart-output", line, sizeof(line)) > 0) {
        for (char *s = line; *s; ++s) if ((unsigned char)*s < 32 || (unsigned char)*s > 126) *s = ' ';
        record("UPSTART_OUTPUT %.270s", line);
    }
    record("STARTUP_EVENT_NOT_CONFIRMED");
    back();
}

int main(void) {
    if (getpid() != 1) {
        puts("offline: static AArch64 canary ready");
        return 0;
    }
    if (mount("devtmpfs", "/dev", "devtmpfs", MS_NOSUID, NULL) != 0) fail("devtmpfs");
    if (mount("proc", "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) != 0) fail("proc");
    if (mount("sysfs", "/sys", "sysfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) != 0) fail("sysfs");
    if (mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) != 0) fail("private-mounts");
    record("BEGIN target=sda36 io=readonly-only");
    pid_t waiter = fork();
    if (waiter == 0) observe();
    if (waiter < 0) fail("observer-fork");
    load("/modules/ufshcd-core.ko");
    load("/modules/ufshcd-pltfrm.ko");
    load("/modules/ufs-qcom.ko");
    for (unsigned t = 0; t < 12 && access("/dev/sda36", F_OK) != 0; ++t) sleep(1);
    char b[2048];
    if (read_file("/sys/class/block/sda36/uevent", b, sizeof(b)) <= 0 || !strstr(b, "\nPARTNAME=linux\n")) fail("partition-label");
    if (read_file("/sys/class/block/sda36/size", b, sizeof(b)) <= 0 || strcmp(b, "138688512\n")) fail("partition-size");
    struct stat block;
    if (stat("/dev/sda36", &block) != 0 || !S_ISBLK(block.st_mode)) fail("block-identity");
    if (mount("/dev/sda36", "/check", "ext4", MS_RDONLY | MS_NOSUID | MS_NODEV, "noload")) fail("ext4-ro-noload");
    verify_directory("/check/proc");
    verify_directory("/check/run");
    verify_directory("/check/dev");
    if (mount("proc", "/check/proc", "proc", MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL)) fail("disk-proc");
    if (mount("tmpfs", "/check/run", "tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, "mode=0755,size=8m")) fail("disk-run");
    if (mount("tmpfs", "/check/dev", "tmpfs", MS_NOSUID | MS_NOEXEC, "mode=0755,size=1m")) fail("disk-dev");
    node("/check/dev/null", 1, 3, 0666);
    node("/check/dev/zero", 1, 5, 0666);
    node("/check/dev/urandom", 1, 9, 0666);
    node("/check/dev/tty", 5, 0, 0666);
    node("/check/dev/console", 5, 1, 0600);
    if (mkdir("/check/run/canary-jobs", 0700)) fail("canary-dir");
    static const char job[] = "description \"Internal root canary\"\nstart on startup\ntask\nconsole none\nexec /bin/sh -ec 'read -r n </proc/1/comm; printf \"startup-event:%s\\n\" \"$n\" >/run/pid1-ready'\n";
    int jobfd = open("/check/run/canary-jobs/canary.conf", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (jobfd < 0) fail("canary-open");
    if (write(jobfd, job, sizeof(job) - 1) != (ssize_t)(sizeof(job) - 1)) fail("canary-write");
    close(jobfd);
    int logfd = open("/check/run/upstart-output", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (logfd < 0) fail("upstart-log");
    record("EXEC_DISK_UPSTART pid=1 root=sda36 jobs=canary-only");
    if (dup2(logfd, STDOUT_FILENO) < 0 || dup2(logfd, STDERR_FILENO) < 0) fail("upstart-log-dup");
    close(logfd);
    if (chroot("/check") || chdir("/")) fail("chroot");
    char *const argv[] = {"/sbin/init.upstart", "--confdir=/run/canary-jobs", "--no-dbus", "--verbose", NULL};
    char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "HOME=/", "LANG=C", NULL};
    execve(argv[0], argv, env);
    dprintf(STDERR_FILENO, "execve failed errno=%d\n", errno);
    for (;;) pause();
}
