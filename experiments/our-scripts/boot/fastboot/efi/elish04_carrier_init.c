#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <unistd.h>

int main(void) {
    int fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
    if (fd < 0) return 1;
    dprintf(fd, "<3>ELISH04-CARRIER BEGIN stock-kernel-v3-header-test\n");
    mkdir("/proc", 0555);
    mkdir("/sys", 0555);
    mount("proc", "/proc", "proc", MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL);
    mount("sysfs", "/sys", "sysfs", MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL);
    struct utsname u;
    if (uname(&u) == 0)
        dprintf(fd, "<3>ELISH04-CARRIER COMPLETE kernel=%s\n", u.release);
    else
        dprintf(fd, "<3>ELISH04-CARRIER COMPLETE kernel=unknown errno=%d\n", errno);
    sleep(8);
    dprintf(fd, "<3>ELISH04-CARRIER REBOOT bootloader\n");
    syscall(SYS_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2, LINUX_REBOOT_CMD_RESTART2, "bootloader");
    dprintf(fd, "<3>ELISH04-CARRIER REBOOT failed errno=%d\n", errno);
    for (;;) pause();
}
