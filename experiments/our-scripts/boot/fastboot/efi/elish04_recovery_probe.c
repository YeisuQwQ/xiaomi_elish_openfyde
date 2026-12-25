#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/audit.h>
#include <linux/capability.h>
#include <linux/filter.h>
#include <linux/magic.h>
#include <linux/seccomp.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int network_off(void) {
    struct sock_filter rules[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, arch)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, AUDIT_ARCH_AARCH64, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_socket, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EACCES),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_connect, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EACCES),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_io_uring_setup, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EACCES),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {.len = sizeof(rules) / sizeof(rules[0]), .filter = rules};
    return prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p, 0, 0);
}

static int have_caps(void) {
    struct __user_cap_header_struct hdr = {.version = _LINUX_CAPABILITY_VERSION_3, .pid = 0};
    struct __user_cap_data_struct caps[2] = {0};
    return syscall(SYS_capget, &hdr, caps) || caps[0].effective || caps[0].permitted || caps[0].inheritable ||
           caps[1].effective || caps[1].permitted || caps[1].inheritable;
}

static int child(const char *label, const char *path, const char *option) {
    pid_t p = fork();
    if (p < 0) return 125;
    if (!p) {
        if (setpgid(0, 0)) _exit(125);
        char *argv[] = {(char *)path, (char *)option, NULL};
        char *env[] = {"PATH=/bin", "HOME=/tmp", "TMPDIR=/tmp", "LC_ALL=C", "LD_BIND_NOW=1",
                       "LD_LIBRARY_PATH=/lib64:/usr/lib64", NULL};
        execve(path, argv, env);
        dprintf(STDERR_FILENO, "ELISH04-REC EXEC %s errno=%d\n", label, errno);
        _exit(126);
    }
    int status = 0, timed = 0;
    for (unsigned i = 0;; ++i) {
        pid_t n = waitpid(p, &status, WNOHANG);
        if (n == p) break;
        if (n < 0 && errno != EINTR) return 125;
        if (i == 450) { kill(-p, SIGKILL); kill(p, SIGKILL); timed = 1; }
        if (i >= 475) return 124;
        struct timespec delay = {.tv_sec = 0, .tv_nsec = 100000000};
        nanosleep(&delay, NULL);
    }
    int sig = WIFSIGNALED(status) ? WTERMSIG(status) : 0;
    int rc = WIFEXITED(status) ? WEXITSTATUS(status) : -1;
    printf("ELISH04-REC EXIT probe=%s status=%d signal=%d timed=%d\n", label, rc, sig, timed);
    return rc || sig || timed;
}

static int run(const char *path, int fixture) {
    struct statfs fs;
    struct stat st;
    struct rlimit zero = {0, 0};
    int root = open(path, O_RDONLY | O_CLOEXEC | O_DIRECTORY | O_NOFOLLOW);
    if (root < 0 || geteuid() != 0 || fstatfs(root, &fs) ||
        (fs.f_type != TMPFS_MAGIC && (!fixture || fs.f_type != RAMFS_MAGIC)) ||
        fstat(root, &st) || st.st_uid != 0 || (st.st_mode & 0022)) {
        fprintf(stderr, "ELISH04-REC STOP not a root-owned RAM directory\n");
        return 125;
    }
    if (setrlimit(RLIMIT_CORE, &zero) || fchdir(root) || chroot(".") || chdir("/")) {
        fprintf(stderr, "ELISH04-REC STOP chroot errno=%d\n", errno);
        return 125;
    }
    close(root);
    if (setgroups(0, NULL) || setgid(1000) || setuid(1000) ||
        getuid() != 1000 || geteuid() != 1000 || getgid() != 1000 || getegid() != 1000 ||
        have_caps() || network_off()) {
        fprintf(stderr, "ELISH04-REC STOP privileges/network errno=%d\n", errno);
        return 125;
    }
    puts("ELISH04-REC isolated RAM tree; uid=1000; socket denied; no graphical session");
    int chrome = child("chrome-version", "/opt/google/chrome/chrome", "--version");
    int libs = child("libraries", "/sbin/elish04-check", "libs");
    return chrome || libs;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);
    close(STDIN_FILENO);
    closefrom(3);
    int fixture = getpid() == 1;
    if (!fixture) {
        if (argc != 2 || strncmp(argv[1], "/tmp/elish04-", 13)) return 125;
        const char *suffix = argv[1] + 13;
        if (!*suffix || strlen(suffix) > 48 || strspn(suffix, "0123456789abcdefghijklmnopqrstuvwxyz-") != strlen(suffix))
            return 125;
    }
    int status = run(fixture ? "/payload" : argv[1], fixture);
    printf("ELISH04-REC DONE status=%d\n", status);
    if (fixture) for (;;) pause();
    return status;
}
