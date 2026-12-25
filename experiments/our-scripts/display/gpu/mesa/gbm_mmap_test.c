#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <errno.h>
#include <string.h>
#include <gbm.h>

static void show_seccomp(void) {
    FILE *f = fopen("/proc/self/status", "r");
    char l[256];
    while (f && fgets(l, sizeof(l), f)) if (!strncmp(l, "Seccomp", 7)) printf("SELF %s", l);
    if (f) fclose(f);
}

int main(void) {
    show_seccomp();
    const char *devs[] = {"/dev/dri/card0", "/dev/dri/renderD128"};
    for (int i = 0; i < 2; i++) {
        int fd = open(devs[i], O_RDWR);
        printf("open %s fd=%d errno=%d\n", devs[i], fd, errno);
        if (fd < 0) continue;
        struct gbm_device *g = gbm_create_device(fd);
        printf("  gbm_create_device=%p backend=%s\n", (void*)g, g ? gbm_device_get_backend_name(g) : "null");
        if (!g) continue;
        struct gbm_bo *bo = gbm_bo_create(g, 128, 128, GBM_FORMAT_ARGB8888, GBM_BO_USE_RENDERING | GBM_BO_USE_SCANOUT);
        printf("  gbm_bo_create=%p errno=%d (%s)\n", (void*)bo, errno, strerror(errno));
        if (bo) {
            uint32_t stride = 0;
            void *map_data = NULL;
            void *p = gbm_bo_map(bo, 0, 0, 128, 128, GBM_BO_TRANSFER_READ_WRITE, &stride, &map_data);
            printf("  gbm_bo_map=%p stride=%u errno=%d (%s)\n", p, stride, errno, strerror(errno));
            if (p) {
                memset(p, 0x7f, 256);
                gbm_bo_unmap(bo, map_data);
                printf("  memset 256 bytes OK!\n");
            }
            gbm_bo_destroy(bo);
        }
        gbm_device_destroy(g);
        close(fd);
    }
    return 0;
}
