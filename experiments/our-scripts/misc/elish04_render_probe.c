#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdint.h>
#include <gbm.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>

#define GBM_XRGB8888 0x34325258

int main(void) {
    setvbuf(stdout, NULL, _IONBF, 0);
    struct gbm_device *gbm = gbm_create_device(3);
    if (!gbm) { printf("R gbm_create_device failed errno=%d\n", errno); return 2; }
    printf("R gbm_backend=%s\n", gbm_device_get_backend_name(gbm));
    EGLDisplay dpy = eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, gbm, NULL);
    EGLint maj = 0, min = 0;
    if (dpy == EGL_NO_DISPLAY || !eglInitialize(dpy, &maj, &min)) {
        printf("R EGL init failed err=0x%x\n", eglGetError());
        gbm_device_destroy(gbm);
        return 3;
    }
    printf("R EGL %d.%d vendor=%.60s\n", maj, min, eglQueryString(dpy, EGL_VENDOR));
    if (!eglBindAPI(EGL_OPENGL_ES_API)) printf("R bind ES failed\n");

    EGLConfig configs[256];
    EGLint count = 0;
    if (!eglGetConfigs(dpy, configs, 256, &count)) {
        printf("R eglGetConfigs failed err=0x%x\n", eglGetError());
        count = 0;
    }
    printf("R CONFIG count=%d\n", count);
    EGLConfig cfg = NULL;
    for (EGLint i = 0; i < count; i++) {
        EGLint vid = 0, surf = 0, render = 0, r = 0, g = 0, b = 0, a = 0, alpha = 0;
        eglGetConfigAttrib(dpy, configs[i], EGL_NATIVE_VISUAL_ID, &vid);
        eglGetConfigAttrib(dpy, configs[i], EGL_SURFACE_TYPE, &surf);
        eglGetConfigAttrib(dpy, configs[i], EGL_RENDERABLE_TYPE, &render);
        eglGetConfigAttrib(dpy, configs[i], EGL_RED_SIZE, &r);
        eglGetConfigAttrib(dpy, configs[i], EGL_GREEN_SIZE, &g);
        eglGetConfigAttrib(dpy, configs[i], EGL_BLUE_SIZE, &b);
        eglGetConfigAttrib(dpy, configs[i], EGL_ALPHA_SIZE, &a);
        eglGetConfigAttrib(dpy, configs[i], EGL_ALPHA_SIZE, &alpha);
        if (vid == GBM_XRGB8888 && (surf & EGL_WINDOW_BIT) && (render & EGL_OPENGL_ES2_BIT)) {
            printf("R CFG idx=%d vid=0x%x rgb=%d/%d/%d a=%d surf=0x%x render=0x%x\n", i, vid, r, g, b, a, surf, render);
            if (!cfg) cfg = configs[i];
        }
    }
    if (!cfg) {
        printf("R no EGL config with native visual XRGB8888\n");
        eglTerminate(dpy); gbm_device_destroy(gbm); return 4;
    }

    struct gbm_surface *gs = gbm_surface_create(gbm, 64, 64, GBM_FORMAT_XRGB8888,
                                                GBM_BO_USE_SCANOUT | GBM_BO_USE_RENDERING);
    if (!gs) {
        printf("R gbm_surface_create failed errno=%d\n", errno);
        eglTerminate(dpy); gbm_device_destroy(gbm); return 5;
    }
    EGLSurface ws = eglCreateWindowSurface(dpy, cfg, (EGLNativeWindowType)gs, NULL);
    if (ws == EGL_NO_SURFACE) {
        printf("R window surface failed err=0x%x (0x%x)\n", eglGetError(), (unsigned)eglGetError());
        gbm_surface_destroy(gs); eglTerminate(dpy); gbm_device_destroy(gbm); return 6;
    }
    printf("R window surface created\n");
    EGLint cattrs[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    EGLContext ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, cattrs);
    if (ctx == EGL_NO_CONTEXT) {
        printf("R context failed err=0x%x\n", eglGetError());
        eglDestroySurface(dpy, ws); gbm_surface_destroy(gs); eglTerminate(dpy); gbm_device_destroy(gbm); return 7;
    }
    if (!eglMakeCurrent(dpy, ws, ws, ctx)) {
        printf("R makecurrent failed err=0x%x\n", eglGetError());
        eglDestroyContext(dpy, ctx); eglDestroySurface(dpy, ws); gbm_surface_destroy(gs); eglTerminate(dpy); gbm_device_destroy(gbm); return 8;
    }
    const char *v = (const char *)glGetString(GL_VENDOR);
    const char *r = (const char *)glGetString(GL_RENDERER);
    const char *ver = (const char *)glGetString(GL_VERSION);
    printf("R GL vendor=%.60s\n", v ? v : "null");
    printf("R GL renderer=%.60s\n", r ? r : "null");
    printf("R GL version=%.60s\n", ver ? ver : "null");
    printf("R GL GLSL=%.60s\n", (const char *)glGetString(GL_SHADING_LANGUAGE_VERSION));
    while (glGetError() != GL_NO_ERROR) {}
    glViewport(0, 0, 64, 64);
    glClearColor(0.25f, 0.5f, 0.75f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    glFinish();
    GLenum e1 = glGetError();
    unsigned char px[4] = { 0, 0, 0, 0 };
    glReadPixels(32, 32, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, px);
    GLenum e2 = glGetError();
    printf("R PIXEL center=%u,%u,%u,%u err_clear=0x%x err_read=0x%x\n", px[0], px[1], px[2], px[3], e1, e2);
    unsigned char full[64 * 64 * 4];
    memset(full, 0, sizeof(full));
    glReadPixels(0, 0, 64, 64, GL_RGBA, GL_UNSIGNED_BYTE, full);
    GLenum e3 = glGetError();
    unsigned long nonzero = 0, right = 0;
    for (int i = 0; i < 64 * 64 * 4; i += 4) {
        if (full[i] || full[i + 1] || full[i + 2]) nonzero++;
        if (full[i] >= 50 && full[i] <= 80 && full[i + 1] >= 115 && full[i + 1] <= 140 &&
            full[i + 2] >= 175 && full[i + 2] <= 205) right++;
    }
    printf("R FULL nonzero=%lu right=%lu of 4096 err=0x%x\n", nonzero, right, e3);
    EGLBoolean sw = eglSwapBuffers(dpy, ws);
    printf("R SWAP eglSwapBuffers=%d err=0x%x\n", (int)sw, eglGetError());
    struct gbm_bo *bo = gbm_surface_lock_front_buffer(gs);
    if (bo) {
        int fd = gbm_bo_get_fd(bo);
        printf("R FRONT bo=%ux%u stride=%u format=0x%x fd=%d\n", gbm_bo_get_width(bo), gbm_bo_get_height(bo),
               gbm_bo_get_stride(bo), gbm_bo_get_format(bo), fd);
        if (fd >= 0) {
            uint32_t stride = 0;
            void *map_data = NULL;
            void *map = gbm_bo_map(bo, 0, 0, 64, 64, GBM_BO_TRANSFER_READ, &stride, &map_data);
            printf("R FRONT map=%s stride=%u\n", map ? "ok" : "null", stride);
            if (map) {
                unsigned char *p = (unsigned char *)map;
                printf("R FRONT pixel=%u,%u,%u,%u\n", p[0], p[1], p[2], p[3]);
                gbm_bo_unmap(bo, map_data);
            }
            close(fd);
        }
        gbm_surface_release_buffer(gs, bo);
    } else printf("R FRONT lock failed errno=%d\n", errno);
    eglMakeCurrent(dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(dpy, ctx);
    eglDestroySurface(dpy, ws);
    gbm_surface_destroy(gs);
    eglTerminate(dpy);
    gbm_device_destroy(gbm);
    printf("R DONE\n");
    return 0;
}
