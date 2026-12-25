
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <signal.h>
#include <sched.h>
#include <sys/sysmacros.h>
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
    int n = snprintf(line, sizeof(line), "E04 DISKPID1 %s %s\n", PROBE_ID, msg);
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


static int exec_trial(int logfd, int pid1) {
    char *const env[] = {"PATH=/usr/sbin:/usr/bin:/sbin:/bin", "HOME=/", "LANG=C", NULL};
    char *const help[] = {"/sbin/init.upstart", "--version", NULL};
    char *const boot[] = {"/sbin/init.upstart", "--confdir=/run/pilot", "--no-dbus", "--verbose", NULL};
    if (dup2(logfd, STDOUT_FILENO) < 0 || dup2(logfd, STDERR_FILENO) < 0) return 110;
    close(logfd);
    if (pid1 && (getpid() != 1 || unshare(CLONE_NEWNS) != 0 || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) != 0 ||
        mount("proc", "/check/proc", "proc", MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC, NULL) != 0)) {
        dprintf(STDERR_FILENO, "pid1 setup errno=%d\n", errno);
        return 111;
    }
    if (chroot("/check") != 0 || chdir("/") != 0) {
        dprintf(STDERR_FILENO, "chroot errno=%d\n", errno);
        return 112;
    }
    execve("/sbin/init.upstart", pid1 ? boot : help, env);
    dprintf(STDERR_FILENO, "execve errno=%d\n", errno);
    return 113;
}

static int trial_status(int status) {
    return WIFEXITED(status) ? WEXITSTATUS(status) : WIFSIGNALED(status) ? 128 + WTERMSIG(status) : 125;
}

static void trial_log(const char *label, const char *path) {
    char b[300];
    ssize_t n = read_file(path, b, sizeof(b));
    if (n <= 0) return;
    for (ssize_t i = 0; i < n; ++i) if ((unsigned char)b[i] < 32 || (unsigned char)b[i] > 126) b[i] = ' ';
    report("%s %s", label, b);
}

static int handoff(void) {
    static const char event[] = "description \"Elish readonly boot probe\"\nstart on startup\ntask\nconsole none\nexec /bin/sh -c 'read -r p </proc/1/comm; printf \"startup-event:%s\\n\" \"$p\" >/run/pid1-ready'\n";
    struct stat v;
    const char *dirs[] = {"/check/dev", "/check/run", "/check/proc"};
    for (unsigned i = 0; i < 3; ++i) {
        if (lstat(dirs[i], &v) != 0 || !S_ISDIR(v.st_mode)) { report("DIRECTORY_MISSING %s", dirs[i]); return 31; }
    }
    unsigned bound = 0;
    int rc = 32;
    if (mount("tmpfs", "/trial", "tmpfs", MS_NOSUID, "mode=0755,size=8m") != 0) { report("TRIAL_TMPFS_FAILED errno=%d", errno); return rc; }
    if (mkdir("/trial/dev", 0755) || mkdir("/trial/run", 0755) || mkdir("/trial/run/pilot", 0700)) goto done;
    if (mknod("/trial/dev/null", S_IFCHR | 0666, makedev(1,3)) ||
        mknod("/trial/dev/zero", S_IFCHR | 0666, makedev(1,5)) ||
        mknod("/trial/dev/tty", S_IFCHR | 0666, makedev(5,0)) ||
        mknod("/trial/dev/console", S_IFCHR | 0600, makedev(5,1)) ||
        mknod("/trial/dev/urandom", S_IFCHR | 0666, makedev(1,9))) goto done;
    if (mount("/trial/dev", "/check/dev", NULL, MS_BIND, NULL) != 0) goto done;
    bound = 1;
    if (mount("/trial/run", "/check/run", NULL, MS_BIND, NULL) != 0) goto done;
    bound = 2;
    int fd = open("/trial/run/pilot/pid1-probe.conf", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) goto done;
    ssize_t n = write(fd, event, sizeof(event)-1);
    close(fd);
    if (n != (ssize_t)(sizeof(event)-1)) goto done;
    fd = open("/trial/version", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) goto done;
    report("UPSTART_VERSION_BEGIN");
    pid_t child = fork();
    if (child == 0) _exit(exec_trial(fd, 0));
    close(fd);
    rc = 33;
    if (child < 0) goto done;
    int status = 0;
    int found = 0;
    for (unsigned t = 0; t < 40; ++t) {
        if (waitpid(child, &status, WNOHANG) == child) { found = 1; break; }
        usleep(100000);
    }
    if (!found) {
        report("UPSTART_VERSION_TIMEOUT");
        kill(child, SIGKILL);
        goto done;
    }
    report("UPSTART_VERSION_END rc=%d", trial_status(status));
    trial_log("UPSTART_VERSION_TEXT", "/trial/version");
    if (trial_status(status) != 0) goto done;
    rc = 34;
    fd = open("/trial/upstart", O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) goto done;
    if (unshare(CLONE_NEWPID | CLONE_NEWNET | CLONE_NEWIPC) != 0) {
        report("ISOLATION_FAILED errno=%d", errno);
        close(fd);
        goto done;
    }
    report("UPSTART_PID1_BEGIN custom-single-job root=physical-ro");
    child = fork();
    if (child == 0) _exit(exec_trial(fd, 1));
    close(fd);
    if (child < 0) goto done;
    rc = 35;
    char msg[96];
    int dead = 0;
    for (unsigned t = 0; t < 48; ++t) {
        if (read_file("/trial/run/pid1-ready", msg, sizeof(msg)) > 0 && !strcmp(msg, "startup-event:init.upstart\n")) {
            report("UPSTART_STARTUP_EVENT_OK pid1=init.upstart job=/bin/sh");
            rc = 0;
            break;
        }
        if (waitpid(child, &status, WNOHANG) == child) {
            report("UPSTART_PID1_EXIT rc=%d", trial_status(status));
            dead = 1;
            break;
        }
        usleep(250000);
    }
    if (rc) {
        trial_log("PID1_READY_TEXT", "/trial/run/pid1-ready");
        trial_log("PID1_LOG", "/trial/upstart");
    }
    if (!dead) { kill(child, SIGKILL); waitpid(child, &status, 0); }
 done:
    if (rc && rc <= 32) report("TRIAL_MOUNTS_OR_CONFIG_FAILED errno=%d", errno);
    if (bound >= 2 && umount2("/check/run", 0) != 0) { report("TRIAL_RUN_UNMOUNT_FAILED errno=%d", errno); if (!rc) rc = 36; }
    if (bound >= 1 && umount2("/check/dev", 0) != 0) { report("TRIAL_DEV_UNMOUNT_FAILED errno=%d", errno); if (!rc) rc = 37; }
    if (umount2("/trial", 0) != 0) { report("TRIAL_TMPFS_UNMOUNT_FAILED errno=%d", errno); if (!rc) rc = 38; }
    return rc;
}

static int probe(void) {
    if (unshare(CLONE_NEWNS) != 0 || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) != 0) { report("PRIVATE_MOUNTS_FAILED errno=%d", errno); return 9; }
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
    if (mount("/dev/sda36", "/check", "ext4", MS_RDONLY | MS_NOSUID | MS_NODEV, "noload") != 0) {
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
    if (!rc) rc = handoff();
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
        for (elapsed = 0; elapsed < 42; ++elapsed) {
            if (waitpid(child, &status, WNOHANG) == child) {
                report("END worker_rc=%d", WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status));
                break;
            }
            sleep(1);
        }
        if (elapsed == 42) { report("WORKER_TIMEOUT"); kill(child, SIGKILL); }
    }
    report("RETURN_BOOTLOADER");
    long rc = syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
    report("REBOOT_RETURN rc=%ld errno=%d", rc, errno);
    for (;;) pause();
}
