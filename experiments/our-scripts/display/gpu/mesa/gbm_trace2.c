#define _GNU_SOURCE
#include <stdio.h>
#include <stdarg.h>
#include <dlfcn.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>

typedef struct gbm_bo gbm_bo;
typedef struct gbm_device gbm_device;

static void wlog(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    char buf[512];
    int n = vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    int fd = open("/tmp/gbm-trace2.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (fd >= 0) { write(fd, buf, n); close(fd); }
}

gbm_bo *gbm_bo_import(gbm_device *g, uint32_t type, void *buf, uint32_t usage) {
    static void *(*rf)(gbm_device*, uint32_t, void*, uint32_t) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_import");
    gbm_bo *r = rf(g, type, buf, usage);
    wlog("IMPORT g=%p type=%u buf=%p usage=0x%x -> bo=%p\n", g, type, buf, usage, r);
    return r;
}

gbm_bo *gbm_bo_import_fd(gbm_device *g, int fd, uint32_t width, uint32_t height, uint32_t fmt, uint32_t stride, uint32_t flags) {
    static void *(*rf)(gbm_device*, int, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_import_fd");
    gbm_bo *r = rf(g, fd, width, height, fmt, stride, flags);
    wlog("IMPORT_FD fd=%d %ux%u fmt=0x%x stride=%u flags=0x%x -> bo=%p\n", fd, width, height, fmt, stride, flags, r);
    return r;
}

gbm_bo *gbm_bo_import_fd_for_plane(gbm_device *g, int fd, uint32_t width, uint32_t height, uint32_t fmt, uint32_t stride, uint64_t mod, uint32_t offset, uint32_t plane, uint32_t flags) {
    static void *(*rf)(gbm_device*, int, uint32_t, uint32_t, uint32_t, uint32_t, uint64_t, uint32_t, uint32_t, uint32_t) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_import_fd_for_plane");
    gbm_bo *r = rf(g, fd, width, height, fmt, stride, mod, offset, plane, flags);
    wlog("IMPORT_FD_FOR_PLANE fd=%d %ux%u fmt=0x%x stride=%u mod=0x%llx off=%u plane=%u flags=0x%x -> bo=%p\n", fd, width, height, fmt, stride, (unsigned long long)mod, offset, plane, flags, r);
    return r;
}
