
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>

static void report(const char *fmt, ...) {
    char msg[384];
    char line[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    int n = snprintf(line, sizeof(line), "E04 DISKRO %s %s\n", PROBE_ID, msg);
    if (n <= 0 || (size_t)n >= sizeof(line)) return;
    int fd = open("/proc/e04mark", O_WRONLY | O_CLOEXEC);
    if (fd >= 0) { write(fd, line, n); close(fd); }
    fd = open("/dev/console", O_WRONLY | O_NOCTTY | O_CLOEXEC);
    if (fd >= 0) { write(fd, line, n); close(fd); }
}

static ssize_t read_file(const char *p, char *dst, size_t capacity) {
    int fd = open(p, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return -1;
    ssize_t n = read(fd, dst, capacity - 1);
    close(fd);
    if (n >= 0) dst[n] = 0;
    return n;
}

static int load(const char *p) {
    report("MODULE_BEGIN %s", p);
    int fd = open(p, O_RDONLY | O_CLOEXEC);
    if (fd < 0) { report("MODULE_OPEN_ERROR %d", errno); return 1; }
    long rc = syscall(SYS_finit_module, fd, "", 0);
    int error = rc < 0 ? errno : 0;
    close(fd);
    report("MODULE_END %s rc=%ld errno=%d", p, rc, error);
    return error != 0 && error != EEXIST;
}

static int probe(void) {
    const char *parts[] = {"/modules/ufshcd-core.ko", "/modules/ufshcd-pltfrm.ko", "/modules/ufs-qcom.ko"};
    for (unsigned i = 0; i < sizeof(parts)/sizeof(parts[0]); ++i) if (load(parts[i])) return 10 + i;
    char b[4096];
    unsigned i;
    for (i = 0; i < 18 && access("/dev/sda36", F_OK) != 0; ++i) sleep(1);
    if (read_file("/sys/class/block/sda36/uevent", b, sizeof(b)) < 0 || !strstr(b, "\nPARTNAME=linux\n")) {
        report("PARTITION_NAME_MISSING_OR_WRONG elapsed=%u", i);
        return 20;
    }
    if (read_file("/sys/class/block/sda36/size", b, sizeof(b)) < 0 || strcmp(b, "138688512\n")) {
        report("PARTITION_SIZE_MISMATCH");
        return 21;
    }
    struct stat sb;
    if (stat("/dev/sda36", &sb) != 0 || !S_ISBLK(sb.st_mode)) return 22;
    report("PARTITION_OK sda36 linux sectors=138688512; MOUNT_BEGIN");
    if (mount("/dev/sda36", "/check", "ext4", MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, "noload") != 0) {
        report("MOUNT_FAILED errno=%d", errno);
        return 23;
    }
    struct statvfs fs;
    int rc = 0;
    if (statvfs("/check", &fs) != 0 || !(fs.f_flag & ST_RDONLY)) {
        report("FILESYSTEM_RO_CHECK_FAILED");
        rc = 24;
    } else {
        report("EXT4_RO_OK total=%llu available=%llu", (unsigned long long)fs.f_blocks * fs.f_frsize, (unsigned long long)fs.f_bavail * fs.f_frsize);
        ssize_t n = readlink("/check/sbin/init", b, sizeof(b)-1);
        if (n >= 0) { b[n] = 0; report("INIT_LINK %s", b); }
        ssize_t m = read_file("/check/sbin/init.upstart", b, sizeof(b));
        if (m >= 64 && !memcmp(b, "\177ELF", 4) && b[4] == 2 && b[5] == 1 && (unsigned char)b[18] == 183 && b[19] == 0) {
            report("UPSTART_ELF_AARCH64_OK");
        } else {
            report("UPSTART_ELF_CHECK_FAILED");
            rc = 25;
        }
    }
    if (umount2("/check", 0) != 0) { report("UNMOUNT_FAILED errno=%d", errno); return 26; }
    report("UNMOUNT_OK");
    return rc;
}

int main(void) {
    if (getpid() != 1) {
        puts("offline validation: PID 1 required for device probe");
        return 0;
    }
    mount("devtmpfs", "/dev", "devtmpfs", 0, 0);
    mount("proc", "/proc", "proc", 0, 0);
    mount("sysfs", "/sys", "sysfs", 0, 0);
    struct utsname uts;
    if (uname(&uts) == 0) report("BEGIN kernel=%s", uts.release);
    else report("BEGIN uname failed");
    pid_t child = fork();
    if (child == 0) _exit(probe());
    if (child < 0) report("FORK_FAILED errno=%d", errno);
    else {
        int status = 0;
        unsigned elapsed;
        for (elapsed = 0; elapsed < 32; ++elapsed) {
            if (waitpid(child, &status, WNOHANG) == child) {
                report("END worker_rc=%d", WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status));
                break;
            }
            sleep(1);
        }
        if (elapsed == 32) { report("WORKER_TIMEOUT"); kill(child, SIGKILL); }
    }
    report("RETURN_BOOTLOADER");
    long rc = syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
    report("REBOOT_RETURN rc=%ld errno=%d", rc, errno);
    for (;;) pause();
}
