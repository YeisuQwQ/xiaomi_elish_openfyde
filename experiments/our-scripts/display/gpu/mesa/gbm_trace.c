#define _GNU_SOURCE
#include <stdio.h>
#include <dlfcn.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>
#define GBM_BO_USE_SCANOUT_LOCAL (1U << 0)

typedef struct gbm_device gbm_device;
typedef struct gbm_bo gbm_bo;
typedef struct gbm_surface gbm_surface;

static void logf_to_file(const char *fmt, unsigned long long a1, unsigned long long a2, unsigned long long a3, unsigned long long a4, unsigned long long a5, unsigned long long a6, void *ret) {
    char buf[512];
    int n = snprintf(buf, sizeof(buf), fmt, a1, a2, a3, a4, a5, a6);
    int fd = open("/tmp/gbm-trace.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (fd >= 0) {
        write(fd, buf, n);
        dprintf(fd, " -> ret=%p\n", ret);
        close(fd);
    }
}

gbm_bo *gbm_bo_create(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, uint32_t flags) {
    static gbm_bo *(*real_f)(gbm_device*, uint32_t, uint32_t, uint32_t, uint32_t) = 0;
    if (!real_f) real_f = dlsym(RTLD_NEXT, "gbm_bo_create");
    gbm_bo *r = real_f(g, w, h, fmt, flags);
    if (flags & GBM_BO_USE_SCANOUT_LOCAL) {
        logf_to_file("GBM_BO_CREATE w=%llu h=%llu fmt=0x%llx flags=0x%llx g=%llx", w, h, fmt, flags, (unsigned long long)g, 0, r);
    }
    return r;
}

gbm_bo *gbm_bo_create_with_modifiers(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, const uint64_t *mods, uint32_t count) {
    static gbm_bo *(*real_f)(gbm_device*, uint32_t, uint32_t, uint32_t, const uint64_t*, uint32_t) = 0;
    if (!real_f) real_f = dlsym(RTLD_NEXT, "gbm_bo_create_with_modifiers");
    gbm_bo *r = real_f(g, w, h, fmt, mods, count);
    if (count <= 16) {
        int fd = open("/tmp/gbm-trace.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
        if (fd >= 0) { dprintf(fd, "GBM_MOD w=%u h=%u fmt=0x%x count=%u first=%llx ret=%p\n", w, h, fmt, count, count? (unsigned long long)mods[0] : 0, r); close(fd); }
    }
    return r;
}

gbm_bo *gbm_bo_create_with_modifiers2(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, const uint64_t *mods, uint32_t count, uint32_t flags) {
    static gbm_bo *(*real_f)(gbm_device*, uint32_t, uint32_t, uint32_t, const uint64_t*, uint32_t, uint32_t) = 0;
    if (!real_f) real_f = dlsym(RTLD_NEXT, "gbm_bo_create_with_modifiers2");
    gbm_bo *r = real_f(g, w, h, fmt, mods, count, flags);
    int fd = open("/tmp/gbm-trace.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (fd >= 0) { dprintf(fd, "GBM_MOD2 w=%u h=%u fmt=0x%x count=%u flags=0x%x mods0=%llx ret=%p\n", w, h, fmt, count, flags, count? (unsigned long long)mods[0]:0, r); close(fd); }
    return r;
}

gbm_surface *gbm_surface_create(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, uint32_t flags) {
    static gbm_surface *(*real_f)(gbm_device*, uint32_t, uint32_t, uint32_t, uint32_t) = 0;
    if (!real_f) real_f = dlsym(RTLD_NEXT, "gbm_surface_create");
    gbm_surface *r = real_f(g, w, h, fmt, flags);
    int fd = open("/tmp/gbm-trace.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (fd >= 0) { dprintf(fd, "GBM_SURF w=%u h=%u fmt=0x%x flags=0x%x ret=%p\n", w, h, fmt, flags, r); close(fd); }
    return r;
}
