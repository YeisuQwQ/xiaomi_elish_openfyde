#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <sys/mman.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

int main(void) {
    int fd = open("/dev/dri/card0", O_RDWR);
    printf("open card0 fd=%d\n", fd);
    int rm = drmSetMaster(fd);
    printf("drmSetMaster rc=%d errno=%d\n", rm, errno);

    drmModeRes *res = drmModeGetResources(fd);
    if (!res) { printf("GetResources failed\n"); return 1; }
    printf("crtcs=%d conns=%d\n", res->count_crtcs, res->count_connectors);
    for (int c = 0; c < res->count_connectors; c++) {
        drmModeConnector *conn = drmModeGetConnector(fd, res->connectors[c]);
        if (!conn) continue;
        printf("  conn %u conn_type=%d modes=%d connection=%d\n", conn->connector_id, conn->connector_type, conn->count_modes, conn->connection);
        for (int m = 0; m < conn->count_modes; m++) {
            printf("    mode[%d] %s %ux%u clock=%u flags=%x\n", m, conn->modes[m].name, conn->modes[m].hdisplay, conn->modes[m].vdisplay, conn->modes[m].clock, conn->modes[m].flags);
        }
        for (int cr = 0; cr < res->count_crtcs; cr++) {
            drmModeCrtc *cc = drmModeGetCrtc(fd, res->crtcs[cr]);
            if (cc) { printf("    CRTC %u current mode_valid=%d fb=%u (%ux%u)\n", cc->crtc_id, cc->mode_valid, cc->buffer_id, cc->mode.hdisplay, cc->mode.vdisplay); drmModeFreeCrtc(cc); }
        }
        if (conn->count_modes > 0 && conn->connection == 1) {
            uint32_t w = conn->modes[0].hdisplay, h = conn->modes[0].vdisplay;
            struct drm_mode_create_dumb cd;
            memset(&cd, 0, sizeof(cd)); cd.width = w; cd.height = h; cd.bpp = 32;
            if (drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &cd) == 0) {
                uint32_t fb_id = 0;
                if (drmModeAddFB(fd, w, h, 24, 32, cd.pitch, cd.handle, &fb_id) == 0) {
                    int sr = drmModeSetCrtc(fd, res->crtcs[0], fb_id, 0, 0, &conn->connector_id, 1, &conn->modes[0]);
                    printf("  SETCRTC %ux%u fb=%u -> rc=%d errno=%d (%s)\n", w, h, fb_id, sr, errno, strerror(errno));
                    struct drm_mode_map_dumb md = { .handle = cd.handle };
                    if (drmIoctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &md) == 0) {
                        uint32_t *p = mmap(NULL, cd.size, PROT_READ|PROT_WRITE, MAP_SHARED, fd, md.offset);
                        if (p != MAP_FAILED) {
                            for (uint32_t y = 0; y < h; y++) {
                                uint32_t color = (y % 200 < 50) ? 0x00ff8000 : (y % 200 < 100) ? 0x00ff00ff : (y % 200 < 150) ? 0x0000ffff : 0xffffffff;
                                for (uint32_t x = 0; x < w; x++) p[y * (cd.pitch / 4) + x] = color;
                            }
                            printf("  Filled colorful stripes into scanout FB! (keeping it 6s)\n");
                            sleep(6);
                        }
                    }
                } else printf("  AddFB failed errno=%d\n", errno);
            }
        }
        drmModeFreeConnector(conn);
    }
    return 0;
}
