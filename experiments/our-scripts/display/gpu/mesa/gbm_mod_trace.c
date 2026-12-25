#define _GNU_SOURCE
#include <stdio.h>
#include <stdarg.h>
#include <dlfcn.h>
#include <stdint.h>
#include <fcntl.h>
#include <unistd.h>

typedef struct gbm_bo gbm_bo;
typedef struct gbm_device gbm_device;
typedef struct gbm_surface gbm_surface;

static void wlog(const char *fmt, ...) {
    va_list ap; va_start(ap, fmt);
    char b[512]; int n = vsnprintf(b, sizeof(b), fmt, ap); va_end(ap);
    int fd = open("/tmp/mod-trace.log", O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC, 0644);
    if (fd >= 0) { write(fd, b, n); close(fd); }
}

uint32_t gbm_bo_get_stride(struct gbm_bo *bo);
uint64_t gbm_bo_get_modifier(struct gbm_bo *bo);

gbm_bo *gbm_bo_create(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, uint32_t flags) {
    static gbm_bo *(*rf)(gbm_device*, uint32_t, uint32_t, uint32_t, uint32_t) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_create");
    gbm_bo *r = rf(g, w, h, fmt, flags);
    if (w >= 800 || (flags & 1)) {
        uint32_t st = r ? gbm_bo_get_stride(r) : 0;
        uint64_t mod = r ? gbm_bo_get_modifier(r) : 0;
        wlog("CREATE w=%u h=%u fmt=0x%x flags=0x%x -> bo=%p stride=%u mod=0x%llx\n", w, h, fmt, flags, r, st, (unsigned long long)mod);
    }
    return r;
}

gbm_bo *gbm_bo_create_with_modifiers(gbm_device *g, uint32_t w, uint32_t h, uint32_t fmt, const uint64_t *mods, uint32_t count) {
    static gbm_bo *(*rf)(gbm_device*, uint32_t, uint32_t, uint32_t, const uint64_t*, uint32_t) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_create_with_modifiers");
    gbm_bo *r = rf(g, w, h, fmt, mods, count);
    uint64_t actual = r ? gbm_bo_get_modifier(r) : 0;
    wlog("CREATE_MOD w=%u h=%u fmt=0x%x count=%u mods=[%llx,%llx,...] -> bo=%p actual_mod=0x%llx\n",
         w, h, fmt, count, count>0?(unsigned long long)mods[0]:0, count>1?(unsigned long long)mods[1]:0, r, (unsigned long long)actual);
    return r;
}

void gbm_bo_destroy(gbm_bo *bo) {
    static void (*rf)(gbm_bo*) = 0;
    if (!rf) rf = dlsym(RTLD_NEXT, "gbm_bo_destroy");
    void *caller = __builtin_return_address(0);
    wlog("DESTROY bo=%p caller=%p\n", bo, caller);
    rf(bo);
}
