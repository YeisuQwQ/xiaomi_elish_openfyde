#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

static void dump(const char *path) {
    char data[16384];
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    ssize_t len = read(fd, data, sizeof(data) - 1);
    close(fd);
    if (len < 1) return;
    data[len] = 0;
    if (strcmp(path, "/proc/mounts")) {
        printf("ELISH_LAB %s\n%s", path, data);
        if (data[len - 1] != '\n') puts("");
        return;
    }
    char *rest = NULL;
    for (char *line = strtok_r(data, "\n", &rest); line; line = strtok_r(NULL, "\n", &rest)) {
        if (strstr(line, " / ") || strstr(line, " /mnt/stateful_partition ") ||
            strstr(line, " /mnt/chromeos_metadata_partition ") ||
            strstr(line, " /var ") || strstr(line, " /home/chronos "))
            printf("ELISH_LAB mount %s\n", line);
    }
}

static void show_rootdev(int whole) {
    printf("ELISH_LAB rootdev mode=%s\n", whole ? "disk" : "partition");
    fflush(stdout);
    pid_t pid = fork();
    if (pid == 0) {
        if (whole) execl("/usr/bin/rootdev", "rootdev", "-s", "-d", (char *)0);
        else execl("/usr/bin/rootdev", "rootdev", "-s", (char *)0);
        _exit(127);
    }
    int status = 0;
    if (pid > 0 && waitpid(pid, &status, 0) == pid) {
        if (WIFEXITED(status)) printf("ELISH_LAB rootdev exit=%d\n", WEXITSTATUS(status));
        if (WIFSIGNALED(status)) printf("ELISH_LAB rootdev signal=%d\n", WTERMSIG(status));
    }
}

static void log_tail(const char *path) {
    char data[4097];
    char resolved[PATH_MAX];
    if (!realpath(path, resolved) || strncmp(resolved, "/var/log/", 9)) return;
    int fd = open(resolved, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return;
    struct stat info;
    if (fstat(fd, &info) || !S_ISREG(info.st_mode)) {
        close(fd);
        return;
    }
    off_t start = info.st_size > 4096 ? info.st_size - 4096 : 0;
    ssize_t size = pread(fd, data, sizeof(data) - 1, start);
    close(fd);
    if (size <= 0) return;
    data[size] = 0;
    printf("ELISH_LAB log-tail %s\n%s\n", path, data);
}

static int watch_mounts(void) {
    int last = -1;
    for (unsigned i = 0; i < 600; ++i) {
        int seen = 0;
        char line[4096];
        FILE *mounts = fopen("/proc/mounts", "r");
        if (mounts) {
            while (fgets(line, sizeof(line), mounts)) {
                if (strstr(line, " /mnt/stateful_partition ")) seen |= 1;
                if (strstr(line, " /var ")) seen |= 2;
                if (strstr(line, " /home/chronos ")) seen |= 4;
                if (strstr(line, " /mnt/chromeos_metadata_partition ")) seen |= 8;
            }
            fclose(mounts);
        }
        if (access("/sys/class/tpm/tpm0/dev", R_OK) == 0) seen |= 16;
        if (seen != last) {
            printf("ELISH_LAB mount-watch state=%d var=%d chronos=%d metadata=%d tpm=%d\n",
                   !!(seen & 1), !!(seen & 2), !!(seen & 4), !!(seen & 8), !!(seen & 16));
            dump("/proc/uptime");
            dump("/proc/mounts");
            fflush(stdout);
            last = seen;
        }
        if (i == 420 || i == 540) {
            log_tail("/var/log/ui/ui.LATEST");
            log_tail("/var/log/chrome/chrome");
            log_tail("/var/log/chrome/chrome.LATEST");
            log_tail("/var/log/messages");
            fflush(stdout);
        }
        usleep(250000);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "watch")) return watch_mounts();
    const char *job = getenv("JOB");
    const char *event = getenv("UPSTART_EVENTS");
    printf("ELISH_LAB event=%s job=%s\n", event ? event : "?", job ? job : "?");
    const char *reason = getenv("SHUTDOWN_REASON");
    if (reason) printf("ELISH_LAB shutdown reason=%s\n", reason);
    struct stat root;
    if (stat("/", &root) == 0)
        printf("ELISH_LAB root major=%u minor=%u\n", major(root.st_dev), minor(root.st_dev));
    dump("/proc/uptime");
    dump("/proc/cmdline");
    dump("/sys/class/block/sda1/uevent");
    dump("/sys/class/block/sda3/uevent");
    dump("/sys/class/block/sda36/uevent");
    dump("/sys/class/tpm/tpm0/dev");
    dump("/proc/mounts");
    dump("/run/expand-stateful-early.log");
    show_rootdev(0);
    show_rootdev(1);
    return 0;
}
