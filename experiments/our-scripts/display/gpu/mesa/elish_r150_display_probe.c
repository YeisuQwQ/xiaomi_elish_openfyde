#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <unistd.h>

#include <drm.h>
#include <drm_fourcc.h>
#include <drm_mode.h>

static void fail(const char *message) {
    printf("DISPLAY_LAB FAIL %s errno=%d\n", message, errno);
    for (;;) pause();
}

static int endpoint(const char *directory, const char *name, unsigned max) {
    char path[64];
    for (unsigned n = 0; n < max; ++n) {
        snprintf(path, sizeof(path), "%s/%s%u", directory, name, n);
        int fd = open(path, O_RDWR | O_CLOEXEC | O_NONBLOCK);
        if (fd < 0) continue;
        char driver[32] = {0};
        struct drm_version v = {.name = driver, .name_len = sizeof(driver) - 1};
        if (ioctl(fd, DRM_IOCTL_VERSION, &v) == 0 && !strcmp(driver, "virtio_gpu")) return fd;
        close(fd);
    }
    return -1;
}

static int find_display(int fd, struct drm_mode_crtc *crtc, uint32_t *connector) {
    uint32_t crtcs[16], connectors[16], encoders[16];
    struct drm_mode_modeinfo modes[128];
    struct drm_mode_card_res res = {0};
    res.crtc_id_ptr = (uintptr_t)crtcs;
    res.connector_id_ptr = (uintptr_t)connectors;
    res.count_crtcs = res.count_connectors = 16;
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || res.count_crtcs > 16 || res.count_connectors > 16) return 0;
    for (uint32_t i = 0; i < res.count_connectors; ++i) {
        struct drm_mode_get_connector conn = {.connector_id = connectors[i]};
        conn.modes_ptr = (uintptr_t)modes;
        conn.encoders_ptr = (uintptr_t)encoders;
        conn.count_modes = 128;
        conn.count_encoders = 16;
        if (ioctl(fd, DRM_IOCTL_MODE_GETCONNECTOR, &conn) || conn.connection != 1 || !conn.count_modes ||
            conn.count_modes > 128 || !conn.count_encoders || conn.count_encoders > 16) continue;
        for (unsigned j = 0; j < conn.count_encoders; ++j) {
            struct drm_mode_get_encoder enc = {.encoder_id = encoders[j]};
            if (ioctl(fd, DRM_IOCTL_MODE_GETENCODER, &enc)) continue;
            for (unsigned k = 0; k < res.count_crtcs; ++k) {
                if (!(enc.possible_crtcs & (1u << k))) continue;
                unsigned best = 0;
                for (unsigned m = 1; m < conn.count_modes; ++m)
                    if (modes[m].type & DRM_MODE_TYPE_PREFERRED) { best = m; break; }
                if (!modes[best].hdisplay || !modes[best].vdisplay || modes[best].hdisplay > 4096 || modes[best].vdisplay > 4096)
                    continue;
                crtc->crtc_id = crtcs[k];
                crtc->mode = modes[best];
                crtc->mode_valid = 1;
                *connector = conn.connector_id;
                crtc->set_connectors_ptr = (uintptr_t)connector;
                crtc->count_connectors = 1;
                return 1;
            }
        }
    }
    return 0;
}

static void frame(int fd, struct drm_mode_crtc *crtc, uint32_t rgb) {
    struct drm_mode_create_dumb buffer = {.width = crtc->mode.hdisplay, .height = crtc->mode.vdisplay, .bpp = 32};
    if (ioctl(fd, DRM_IOCTL_MODE_CREATE_DUMB, &buffer) || !buffer.size || buffer.size > 128u * 1024u * 1024u) fail("allocate-dumb");
    struct drm_mode_map_dumb map = {.handle = buffer.handle};
    if (ioctl(fd, DRM_IOCTL_MODE_MAP_DUMB, &map)) fail("map-dumb");
    uint8_t *pixels = mmap(NULL, buffer.size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, map.offset);
    if (pixels == MAP_FAILED || buffer.pitch < buffer.width * 4u || buffer.size < (uint64_t)buffer.pitch * buffer.height)
        fail("map-pixels");
    for (unsigned y = 0; y < buffer.height; ++y) {
        uint32_t *row = (uint32_t *)(pixels + (size_t)y * buffer.pitch);
        for (unsigned x = 0; x < buffer.width; ++x) {
            int inside = x >= buffer.width / 4 && x < buffer.width * 3 / 4 && y >= buffer.height / 4 && y < buffer.height * 3 / 4;
            row[x] = inside ? rgb : (((x / 40) ^ (y / 40)) & 1u ? 0x293548u : 0x101822u);
        }
    }
    struct drm_mode_fb_cmd2 fb = {.width = buffer.width, .height = buffer.height, .pixel_format = DRM_FORMAT_XRGB8888};
    fb.handles[0] = buffer.handle;
    fb.pitches[0] = buffer.pitch;
    if (ioctl(fd, DRM_IOCTL_MODE_ADDFB2, &fb)) fail("add-framebuffer");
    crtc->fb_id = fb.fb_id;
    if (ioctl(fd, DRM_IOCTL_MODE_SETCRTC, crtc)) fail("set-crtc");
    struct drm_mode_fb_dirty_cmd dirty = {.fb_id = fb.fb_id};
    if (ioctl(fd, DRM_IOCTL_MODE_DIRTYFB, &dirty) && errno != ENOSYS && errno != EINVAL && errno != EOPNOTSUPP)
        fail("dirty-framebuffer");
    munmap(pixels, buffer.size);
}

static int key_present(const uint8_t *bits, unsigned key) {
    return (bits[key / 8] >> (key % 8)) & 1u;
}

static void input_devices(struct pollfd *devices) {
    for (int i = 0; i < 24; ++i) {
        char path[48];
        snprintf(path, sizeof(path), "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        uint8_t keys[KEY_MAX / 8 + 1] = {0}, axes[ABS_MAX / 8 + 1] = {0};
        ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys);
        ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(axes)), axes);
        if (devices[0].fd < 0 && key_present(keys, KEY_A)) devices[0].fd = fd;
        else if (devices[1].fd < 0 && key_present(keys, BTN_LEFT) && key_present(axes, ABS_X) && key_present(axes, ABS_Y))
            devices[1].fd = fd;
        else close(fd);
    }
}

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    if (mount("devtmpfs", "/dev", "devtmpfs", 0, NULL) && errno != EBUSY) fail("devtmpfs");
    int fd = -1;
    struct drm_mode_crtc crtc = {0};
    uint32_t conn = 0;
    for (unsigned tries = 0; tries < 30; ++tries) {
        if (fd < 0) fd = endpoint("/dev/dri", "card", 8);
        if (fd >= 0 && find_display(fd, &crtc, &conn)) break;
        usleep(200000);
    }
    if (!conn) fail("no-connected-virtio-kms-output");
    printf("DISPLAY_LAB mode %ux%u driver=virtio_gpu connector=%u\n", crtc.mode.hdisplay, crtc.mode.vdisplay, conn);
    frame(fd, &crtc, 0x2667c4u);
    struct pollfd input[2] = {{.fd = -1, .events = POLLIN}, {.fd = -1, .events = POLLIN}};
    for (unsigned tries = 0; tries < 30 && (input[0].fd < 0 || input[1].fd < 0); ++tries) {
        input_devices(input);
        if (input[0].fd < 0 || input[1].fd < 0) usleep(200000);
    }
    if (input[0].fd < 0 || input[1].fd < 0) fail("no-virtio-input");
    puts("DISPLAY_LAB ready");
    unsigned seen = 0;
    while (seen != 63u) {
        int pending = poll(input, 2, 15000);
        if (pending <= 0) fail("input-timeout");
        for (int dev = 0; dev < 2; ++dev) {
            if (!(input[dev].revents & POLLIN)) continue;
            struct input_event ev;
            while (read(input[dev].fd, &ev, sizeof(ev)) == sizeof(ev)) {
                if (dev == 0 && ev.type == EV_KEY && ev.code == KEY_A && ev.value <= 1) seen |= ev.value ? 1u : 2u;
                if (dev == 1 && ev.type == EV_ABS && ev.code == ABS_X) seen |= 4u;
                if (dev == 1 && ev.type == EV_ABS && ev.code == ABS_Y) seen |= 8u;
                if (dev == 1 && ev.type == EV_KEY && ev.code == BTN_LEFT && ev.value <= 1) seen |= ev.value ? 16u : 32u;
            }
        }
    }
    frame(fd, &crtc, 0x29a062u);
    puts("DISPLAY_LAB PASS keyboard+absolute-pointer+button+updated-scanout");
    for (;;) pause();
}
