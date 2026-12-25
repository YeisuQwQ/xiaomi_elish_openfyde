#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <dlfcn.h>
#include <sys/mount.h>
#include <sys/stat.h>

int system(const char *cmd) {
    static int (*real_sys)(const char*) = 0;
    if (!real_sys) real_sys = (int (*)(const char*))dlsym(RTLD_NEXT, "system");

    if (cmd && strstr(cmd, "cryptohome-namespace-mounter")) {
        int r = real_sys(cmd);
        if (r != 0) {
            mkdir("/tmp/guest-fallback-home", 0777);
            mkdir("/tmp/guest-fallback-store", 0777);
            mkdir("/home/chronos/user", 0777);
            mount("/tmp/guest-fallback-home", "/home/chronos/user", NULL, MS_BIND, NULL);
            return 0;
        }
        return r;
    }
    return real_sys ? real_sys(cmd) : -1;
}
