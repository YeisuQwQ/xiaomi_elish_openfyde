#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <sys/mman.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

static uint32_t get_prop(int fd, drmModeObjectProperties *props, const char *name) {
    for (uint32_t i = 0; i < props->count_props; i++) {
        drmModePropertyRes *p = drmModeGetProperty(fd, props->props[i]);
        if (!p) continue;
        int ok = strcmp(p->name, name) == 0;
        uint32_t id = p->prop_id;
        drmModeFreeProperty(p);
        if (ok) return id;
    }
    return 0;
}

int main(void) {
    int fd = open("/dev/dri/card0", O_RDWR);
    drmSetMaster(fd);
    drmSetClientCap(fd, DRM_CLIENT_CAP_ATOMIC, 1);
    drmSetClientCap(fd, DRM_CLIENT_CAP_UNIVERSAL_PLANES, 1);

    drmModeRes *res = drmModeGetResources(fd);
    uint32_t conn_id = res->connectors[0], crtc_id = res->crtcs[0];
    drmModeConnector *conn = drmModeGetConnector(fd, conn_id);
    drmModeCrtc *cur_crtc = drmModeGetCrtc(fd, crtc_id);
    drmModeModeInfo mode = conn->modes[0];
    printf("Using mode %s %dx%d\n", mode.name, mode.hdisplay, mode.vdisplay);

    struct drm_mode_create_dumb cd = { .width = mode.hdisplay, .height = mode.vdisplay, .bpp = 32 };
    drmIoctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &cd);
    uint32_t fb_id = 0;
    drmModeAddFB(fd, mode.hdisplay, mode.vdisplay, 24, 32, cd.pitch, cd.handle, &fb_id);

    struct drm_mode_map_dumb md = { .handle = cd.handle };
    drmIoctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &md);
    uint32_t *px = mmap(NULL, cd.size, PROT_READ|PROT_WRITE, MAP_SHARED, fd, md.offset);
    if (px != MAP_FAILED) {
        for (uint32_t y = 0; y < mode.vdisplay; y++) {
            uint32_t c = (y % 300 < 100) ? 0x0000ff00 : (y % 300 < 200) ? 0x00ff00ff : 0x0000ffff;
            for (uint32_t x = 0; x < (uint32_t)mode.hdisplay; x++) px[y * (cd.pitch/4) + x] = c;
        }
        printf("Painted bright green/red/cyan into dumb fb %u\n", fb_id);
    }

    /* find primary plane for crtc */
    drmModePlaneRes *pres = drmModeGetPlaneResources(fd);
    uint32_t plane_id = 0;
    for (uint32_t i = 0; i < pres->count_planes; i++) {
        drmModePlane *pl = drmModeGetPlane(fd, pres->planes[i]);
        if (!pl) continue;
        if (pl->possible_crtcs & (1 << (res->crtcs[0] - 94))) {
            drmModeObjectProperties *pp = drmModeObjectGetProperties(fd, pl->plane_id, DRM_MODE_OBJECT_PLANE);
            uint32_t tid = get_prop(fd, pp, "type");
            uint64_t val = 0;
            for (uint32_t k = 0; k < pp->count_props; k++) if (pp->props[k] == tid) val = pp->prop_values[k];
            if (val == DRM_PLANE_TYPE_PRIMARY) { plane_id = pl->plane_id; }
            drmModeFreeObjectProperties(pp);
        }
        drmModeFreePlane(pl);
    }
    printf("Primary plane for crtc %u: plane_id=%u\n", crtc_id, plane_id);

    drmModeAtomicReq *req = drmModeAtomicAlloc();
    drmModeObjectProperties *cp = drmModeObjectGetProperties(fd, crtc_id, DRM_MODE_OBJECT_CRTC);
    drmModeObjectProperties *connp = drmModeObjectGetProperties(fd, conn_id, DRM_MODE_OBJECT_CONNECTOR);
    drmModeObjectProperties *plp = drmModeObjectGetProperties(fd, plane_id, DRM_MODE_OBJECT_PLANE);

    uint32_t c_active = get_prop(fd, cp, "ACTIVE"), c_modeid = get_prop(fd, cp, "MODE_ID");
    uint32_t p_fb = get_prop(fd, plp, "FB_ID"), p_crtcid = get_prop(fd, plp, "CRTC_ID");
    uint32_t p_x = get_prop(fd, plp, "SRC_X"), p_y = get_prop(fd, plp, "SRC_Y"), p_w = get_prop(fd, plp, "SRC_W"), p_h = get_prop(fd, plp, "SRC_H");
    uint32_t p_crx = get_prop(fd, plp, "CRTC_X"), p_cry = get_prop(fd, plp, "CRTC_Y"), p_crw = get_prop(fd, plp, "CRTC_W"), p_crh = get_prop(fd, plp, "CRTC_H");

    int blob_id = -1;
    if (drmModeCreatePropertyBlob(fd, &mode, sizeof(mode), (uint32_t*)&blob_id) != 0) printf("CreateBlob failed errno=%d\n", errno);
    printf("blob=%d props: c_act=%u c_mode=%u fb=%u crid=%u\n", blob_id, c_active, c_modeid, p_fb, p_crtcid);

    uint32_t objs[] = { conn_id, crtc_id, plane_id };
    drmModeAtomicAddProperty(req, conn_id, get_prop(fd, connp, "CRTC_ID"), crtc_id);
    drmModeAtomicAddProperty(req, crtc_id, c_active, 1);
    drmModeAtomicAddProperty(req, crtc_id, c_modeid, blob_id);
    drmModeAtomicAddProperty(req, plane_id, p_fb, fb_id);
    drmModeAtomicAddProperty(req, plane_id, p_crtcid, crtc_id);
    drmModeAtomicAddProperty(req, plane_id, p_x, 0);
    drmModeAtomicAddProperty(req, plane_id, p_y, 0);
    drmModeAtomicAddProperty(req, plane_id, p_w, (uint64_t)mode.hdisplay << 16);
    drmModeAtomicAddProperty(req, plane_id, p_h, (uint64_t)mode.vdisplay << 16);
    drmModeAtomicAddProperty(req, plane_id, p_crx, 0);
    drmModeAtomicAddProperty(req, plane_id, p_cry, 0);
    drmModeAtomicAddProperty(req, plane_id, p_crw, mode.hdisplay);
    drmModeAtomicAddProperty(req, plane_id, p_crh, mode.vdisplay);

    int r = drmModeAtomicCommit(fd, req, 0, NULL);
    printf("ATOMIC COMMIT rc=%d errno=%d (%s)\n", r, errno, strerror(errno));
    if (r == 0) {
        printf("Holding atomic display for 120s...\n");
        fflush(stdout);
        sleep(120);
    }
    return 0;
}
