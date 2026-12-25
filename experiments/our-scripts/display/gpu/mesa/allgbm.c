#define _GNU_SOURCE
#include <stdio.h>
#include <stdarg.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <unistd.h>

static void logit(const char *name, long a1, long a2, long a3, long a4, long r) {
 int fd=open("/tmp/all-gbm.log",O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC,0644);
 if(fd>=0){dprintf(fd,"%s(0x%lx, 0x%lx, 0x%lx, 0x%lx) = 0x%lx\n",name,a1,a2,a3,a4,r);close(fd);}
}
long __aarch64_swp1_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_swp1_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_swp1_acq_rel",a1,a2,a3,a4,r);
 return r;
}
long __init_cpu_features(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__init_cpu_features");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__init_cpu_features",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_handle(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_handle");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_handle",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_set_user_data(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_set_user_data");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_set_user_data",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_cas1_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_cas1_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_cas1_acq_rel",a1,a2,a3,a4,r);
 return r;
}
long __init_cpu_features_resolver(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__init_cpu_features_resolver");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__init_cpu_features_resolver",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_format(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_format");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_format",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_handle_for_plane(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_handle_for_plane");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_handle_for_plane",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_create(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_create");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_create",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_create_with_modifiers(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_create_with_modifiers");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_create_with_modifiers",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_ldadd4_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_ldadd4_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_ldadd4_rel",a1,a2,a3,a4,r);
 return r;
}
long gbm_device_destroy(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_device_destroy");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_device_destroy",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_bpp(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_bpp");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_bpp",a1,a2,a3,a4,r);
 return r;
}
long gbm_device_get_backend_name(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_device_get_backend_name");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_device_get_backend_name",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_stride(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_stride");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_stride",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_offset(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_offset");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_offset",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_destroy(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_destroy");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_destroy",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_create_with_modifiers2(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_create_with_modifiers2");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_create_with_modifiers2",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_map(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_map");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_map",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_create_with_modifiers2(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_create_with_modifiers2");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_create_with_modifiers2",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_destroy(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_destroy");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_destroy",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_release_buffer(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_release_buffer");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_release_buffer",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_cas8_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_cas8_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_cas8_acq_rel",a1,a2,a3,a4,r);
 return r;
}
long gbm_create_device(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_create_device");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_create_device",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_width(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_width");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_width",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_device(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_device");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_device",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_user_data(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_user_data");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_user_data",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_import(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_import");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_import",a1,a2,a3,a4,r);
 return r;
}
long gbm_device_is_format_supported(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_device_is_format_supported");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_device_is_format_supported",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_create_with_modifiers(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_create_with_modifiers");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_create_with_modifiers",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_create(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_create");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_create",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_ldadd4_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_ldadd4_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_ldadd4_acq_rel",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_fd(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_fd");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_fd",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_ldadd8_relax(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_ldadd8_relax");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_ldadd8_relax",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_fd_for_plane(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_fd_for_plane");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_fd_for_plane",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_modifier(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_modifier");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_modifier",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_lock_front_buffer(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_lock_front_buffer");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_lock_front_buffer",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_stride_for_plane(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_stride_for_plane");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_stride_for_plane",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_plane_count(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_plane_count");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_plane_count",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_write(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_write");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_write",a1,a2,a3,a4,r);
 return r;
}
long gbm_device_get_fd(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_device_get_fd");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_device_get_fd",a1,a2,a3,a4,r);
 return r;
}
long gbm_device_get_format_modifier_plane_count(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_device_get_format_modifier_plane_count");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_device_get_format_modifier_plane_count",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_height(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_height");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_height",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_plane_fd(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_plane_fd");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_plane_fd",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_ldadd8_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_ldadd8_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_ldadd8_acq_rel",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_get_plane_size(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_get_plane_size");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_get_plane_size",a1,a2,a3,a4,r);
 return r;
}
long gbm_bo_unmap(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_bo_unmap");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_bo_unmap",a1,a2,a3,a4,r);
 return r;
}
long gbm_surface_has_free_buffers(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"gbm_surface_has_free_buffers");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("gbm_surface_has_free_buffers",a1,a2,a3,a4,r);
 return r;
}
long __aarch64_swp8_acq_rel(long a1,long a2,long a3,long a4,long a5,long a6) {
 static long (*rf)(long,long,long,long,long,long)=0;
 if(!rf) rf=dlsym(RTLD_NEXT,"__aarch64_swp8_acq_rel");
 long r=rf(a1,a2,a3,a4,a5,a6);
 logit("__aarch64_swp8_acq_rel",a1,a2,a3,a4,r);
 return r;
}
