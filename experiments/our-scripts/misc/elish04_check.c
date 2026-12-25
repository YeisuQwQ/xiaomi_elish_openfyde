#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <gbm.h>
#include <EGL/egl.h>
#include <EGL/eglext.h>

static int libs(void) {
    const char *names[]={"libcrypto.so.3","libssl.so.3","libglib-2.0.so.0","libgobject-2.0.so.0","libgthread-2.0.so.0",
        "libgmodule-2.0.so.0","libgio-2.0.so.0","libbase-core.so","libbase-crypto.so","libbase-dbus.so","libbase-policy.so","libmojo.so"};
    unsigned count=0;
    for (unsigned i=0;i<sizeof(names)/sizeof(*names);i++) {
        if (!dlopen(names[i],RTLD_NOW | RTLD_LOCAL)) printf("failed=%s %.160s\n",names[i],dlerror());
        else count++;
    }
    printf("immediate-load=%u/12\n",count);
    return count!=12;
}

static int gpu(void) {
    struct gbm_device *gbm=gbm_create_device(3);
    if (!gbm) { printf("gbm_create_device failed errno=%d\n",errno);return 2; }
    printf("gbm_backend=%.40s\n",gbm_device_get_backend_name(gbm));
    const uint32_t flags=GBM_BO_USE_SCANOUT | GBM_BO_USE_RENDERING;
    int supported=gbm_device_is_format_supported(gbm,GBM_FORMAT_ARGB8888,flags);
    struct gbm_bo *bo=gbm_bo_create(gbm,128,128,GBM_FORMAT_ARGB8888,flags);
    printf("argb8888_scanout_render supported=%d allocated=%d\n",supported,!!bo);
    int allocated=bo!=NULL;
    if (bo) gbm_bo_destroy(bo);
    EGLDisplay d=eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR,gbm,NULL);
    EGLint major=0,minor=0;
    int ok=d!=EGL_NO_DISPLAY && eglInitialize(d,&major,&minor);
    printf("system_egl=%d version=%d.%d error=0x%x\n",ok,major,minor,eglGetError());
    if (ok) {
        const char *ext=eglQueryString(d,EGL_EXTENSIONS);
        printf("dmabuf_import=%d native_fence=%d\n",!!(ext && strstr(ext,"EGL_EXT_image_dma_buf_import")),!!(ext && strstr(ext,"EGL_ANDROID_native_fence_sync")));
        eglTerminate(d);
    }
    gbm_device_destroy(gbm);
    return !ok?3:!allocated?4:0;
}

int main(int argc,char **argv) {
    setvbuf(stdout,NULL,_IONBF,0);
    if (argc!=2 || getuid()!=1000 || getgid()!=1000) return 125;
    if (!strcmp(argv[1],"libs")) return libs();
    return !strcmp(argv[1],"gpu")?gpu():125;
}
