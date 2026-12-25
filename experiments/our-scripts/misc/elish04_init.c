#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/input.h>
#include <linux/magic.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/auxv.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/statvfs.h>
#include <sys/sysmacros.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <drm.h>

static int klog = -1;
static int ramroot;
static int render = -1;
static int ndev;
static struct pollfd events[48];

static void note(const char *fmt, ...) {
    static struct timespec next;
    char msg[480];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof(msg), fmt, ap);
    va_end(ap);
    for (char *p = msg; *p; ++p) if (*p < 32 || *p > 126) *p = ' ';
    if (klog >= 0) {
        if (next.tv_sec || next.tv_nsec)
            while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &next, NULL) == EINTR) {}
        clock_gettime(CLOCK_MONOTONIC, &next);
        next.tv_nsec += 600000000;
        if (next.tv_nsec >= 1000000000) { ++next.tv_sec; next.tv_nsec -= 1000000000; }
    }
    if (klog < 0 || dprintf(klog, "<3>ELISH04 %s\n", msg) < 0)
        dprintf(STDOUT_FILENO, "ELISH04 %s\n", msg);
}

static void __attribute__((noreturn)) stop(const char *why) {
    note("STOP reason=%s errno=%d no-fallback", why, errno);
    for (;;) pause();
}

static int getstr(const char *path, char *dst, size_t cap) {
    dst[0] = 0;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    ssize_t n = read(fd, dst, cap - 1);
    close(fd);
    if (n <= 0) return 0;
    dst[n] = 0;
    dst[strcspn(dst, "\r\n")] = 0;
    return 1;
}

static int has_line(const char *file, const char *line) {
    FILE *fp = fopen(file, "re");
    if (!fp) return 0;
    char buf[512];
    int ok = 0;
    while (fgets(buf, sizeof(buf), fp)) {
        buf[strcspn(buf, "\r\n")] = 0;
        if (!strcmp(buf, line)) ok = 1;
    }
    fclose(fp);
    return ok;
}

static int partition(int n, const char *expected, const char *first, const char *sectors) {
    char path[96], value[64];
    snprintf(path,sizeof(path),"/sys/class/block/sda%d/uevent",n);
    if (!has_line(path, expected)) return 0;
    snprintf(path,sizeof(path),"/sys/class/block/sda%d/start",n);
    if (!getstr(path,value,sizeof(value)) || strcmp(value,first)) return 0;
    snprintf(path,sizeof(path),"/sys/class/block/sda%d/size",n);
    return getstr(path,value,sizeof(value)) && !strcmp(value,sectors);
}

static void pseudo(const char *path, const char *type) {
    if (mount(type, path, type, MS_RDONLY | MS_NOSUID | MS_NOEXEC | MS_NODEV, NULL)) stop(path);
}

static void volatile_mount(const char *path, const char *options, int devices) {
    struct statfs v;
    if (mount("tmpfs", path, "tmpfs", MS_NOSUID | MS_NOEXEC | (devices ? 0 : MS_NODEV), options) ||
        statfs(path, &v) || v.f_type != TMPFS_MAGIC) stop(path);
}

static void make_node(const char *path, int maj, int min, mode_t permissions) {
    if (mknod(path, S_IFCHR | permissions, makedev(maj, min))) stop(path);
}

static int device(const char *info, const char *node, unsigned expected, unsigned lo, unsigned hi, int rw) {
    char data[32],extra;
    unsigned maj, min;
    if (!getstr(info, data, sizeof(data)) || sscanf(data, "%u:%u%c", &maj, &min, &extra) != 2 ||
        maj != expected || min < lo || min > hi) return -1;
    make_node(node, maj, min, 0600);
    return open(node, (rw ? O_RDWR : O_RDONLY) | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
}

static void isolate(void) {
    struct statfs v;
    struct statvfs flags;
    if (getpid() != 1 || getuid() != 0 || statfs("/", &v)) stop("not-pid1");
    ramroot = v.f_type == TMPFS_MAGIC || v.f_type == RAMFS_MAGIC;
    if (!ramroot) {
        if (v.f_type != EXT4_SUPER_MAGIC || mount(NULL, "/", NULL, MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV, NULL) ||
            statvfs("/", &flags) || !(flags.f_flag & ST_RDONLY)) stop("root-not-readonly");
    }
    pseudo("/proc", "proc");
    pseudo("/sys", "sysfs");
    umask(0);
    volatile_mount("/dev", "mode=0755,size=4m", 1);
    make_node("/dev/kmsg", 1, 11, 0600);
    klog = open("/dev/kmsg", O_WRONLY | O_CLOEXEC | O_NONBLOCK);
    note("BEGIN root=%s init=diagnostic-only log=%s", ramroot ? "ram" : "ext4-ro", klog >= 0 ? "kmsg" : "console");
    make_node("/dev/null", 1, 3, 0666);
    make_node("/dev/zero", 1, 5, 0666);
    make_node("/dev/random", 1, 8, 0444);
    make_node("/dev/urandom", 1, 9, 0444);
    if (mkdir("/dev/dri", 0755) || mkdir("/dev/input", 0755) || mkdir("/dev/shm", 01777)) stop("dev-dirs");
    volatile_mount("/tmp", "mode=1777,size=64m", 0);
    volatile_mount("/run", "mode=0755,size=8m", 0);
    volatile_mount("/dev/shm", "mode=1777,size=32m", 0);
    if (mkdir("/tmp/chronos", 0700) || chown("/tmp/chronos", 1000, 1000)) stop("tmp-user");
    struct stat st;
    if (stat("/", &st)) stop("root-stat");
    if (!ramroot) {
        char uevent[96], parent[256], link[96], p1[256];
        snprintf(uevent, sizeof(uevent), "/sys/dev/block/%u:%u/uevent", major(st.st_dev), minor(st.st_dev));
        if (!has_line(uevent, "PARTNAME=linux") || !has_line(uevent, "PARTN=36") || !has_line(uevent,"DEVNAME=sda36")) stop("unexpected-root");
        if (!getstr("/sys/class/block/sda/dev",parent,sizeof(parent))) stop("parent-missing");
        snprintf(link,sizeof(link),"/sys/dev/block/%u:%u",major(st.st_dev),minor(st.st_dev));
        ssize_t n=readlink(link,p1,sizeof(p1)-1);
        if (n<0 || n>=(ssize_t)sizeof(p1)-1) stop("sysfs-lookup");
        p1[n]=0;
        if (!strstr(p1,"/block/sda/sda36")) stop("unexpected-parent");
        if (!partition(1,"PARTNAME=switch","48","16") ||
            !partition(34,"PARTNAME=userdata","21495808","83886080") ||
            !partition(35,"PARTNAME=esp","105381888","1048576") ||
            !partition(36,"PARTNAME=linux","106430464","138688512")) stop("layout-mismatch");
        note("LAYOUT root=linux:36 dev=%u:%u parent=%s p1=switch:16x512 userdata=34 esp=35",major(st.st_dev),minor(st.st_dev),parent);
    }
    struct utsname u;
    char model[128] = {0};
    if (uname(&u) || strcmp(u.machine,"aarch64")) stop("wrong-arch");
    getstr("/sys/firmware/devicetree/base/model",model,sizeof(model));
    char compatible[64] = {0};
    getstr("/sys/firmware/devicetree/base/compatible",compatible,sizeof(compatible));
    int target = !strcmp(model, "Xiaomi Mi Pad 5 Pro (CSOT)") && !strcmp(compatible,"xiaomi,elish") && !strcmp(u.release,"7.3.0-elish-arm64+");
    int vm = !strcmp(model,"linux,dummy-virt") && !strncmp(u.release,"7.3.0-elish-arm64",17);
    note("SYSTEM model=%s kernel=%s hwcap=0x%lx hwcap2=0x%lx",model,u.release,getauxval(AT_HWCAP),getauxval(AT_HWCAP2));
    if (!target && !vm) stop("model-or-kernel");
    note("ISOLATED dev=private-char-only proc=ro sysfs=ro scratch=tmpfs upstart=off state=not-mounted");
    struct rlimit zero = {0,0};
    if (setrlimit(RLIMIT_CORE,&zero)) stop("core-limit");
}

static void graphics(void) {
    char path[200],node[96],line[128],status[24];
    for (int i=0;i<16;i++) {
        int id = i < 8 ? i : i+120;
        const char *type = i < 8 ? "card" : "renderD";
        snprintf(path,sizeof(path),"/sys/class/drm/%s%d/dev",type,id);
        snprintf(node,sizeof(node),"/dev/dri/%s%d",type,id);
        int fd=device(path,node,226,id,id,i>=8);
        if (fd < 0) continue;
        char driver[64]={0}; struct drm_version v={.name=driver,.name_len=sizeof(driver)-1};
        int ok=ioctl(fd,DRM_IOCTL_VERSION,&v)==0;
        note("DRM node=%s driver=%s version=%d.%d",node,ok?driver:"unknown",v.version_major,v.version_minor);
        if (ok && i>=8 && render<0 && (!strcmp(driver,"msm") || !strcmp(driver,"virtio_gpu"))) render=fd;
        else close(fd);
    }
    DIR *d=opendir("/sys/class/drm"); struct dirent *e;
    while(d && (e=readdir(d))) {
        if (strncmp(e->d_name,"card",4) || !strchr(e->d_name,'-') || strlen(e->d_name)>60) continue;
        snprintf(path,sizeof(path),"/sys/class/drm/%.60s/status",e->d_name);
        if (!getstr(path,status,sizeof(status))) continue;
        snprintf(path,sizeof(path),"/sys/class/drm/%.60s/modes",e->d_name);
        getstr(path,line,sizeof(line));
        note("CONNECTOR name=%.60s status=%s first_mode=%s",e->d_name,status,line);
    }
    if (d) closedir(d);
    if (getstr("/sys/class/graphics/fb0/virtual_size",line,sizeof(line))) note("FRAMEBUFFER size=%s",line);
    note("FIRMWARE files_only sqe=%d gmu=%d zap=%d csot=%d",!access("/lib/firmware/qcom/a650_sqe.fw",R_OK),
        !access("/lib/firmware/qcom/a650_gmu.bin",R_OK),!access("/lib/firmware/qcom/sm8250/xiaomi/elish/a650_zap.mbn",R_OK),
        !access("/lib/firmware/novatek/nt36523-csot.bin",R_OK));
    note("DRIVERS installed msm=%d freedreno=%d virgl=%d svga=%d kms_swrast=%d",
        !access("/usr/lib64/dri/msm_dri.so",R_OK),!access("/usr/lib64/dri/freedreno_dri.so",R_OK),
        !access("/usr/lib64/dri/virgl_dri.so",R_OK),!access("/usr/lib64/dri/svga_dri.so",R_OK),!access("/usr/lib64/dri/kms_swrast_dri.so",R_OK));
}

static void inputs(void) {
    for (int i=0;i<48;i++) {
        char path[96],node[64],name[80]={0};
        snprintf(path,sizeof(path),"/sys/class/input/event%d/dev",i);
        snprintf(node,sizeof(node),"/dev/input/event%d",i);
        int fd=device(path,node,13,64,1048575,0);
        if (fd<0) continue;
        unsigned long kinds=0;
        if (ioctl(fd,EVIOCGNAME(sizeof(name)-1),name)<0 || ioctl(fd,EVIOCGBIT(0,sizeof(kinds)),&kinds)<0) { close(fd);continue; }
        note("INPUT event%d name=%.70s abs=%d key=%d",i,name,!!(kinds&(1ul<<EV_ABS)),!!(kinds&(1ul<<EV_KEY)));
        events[ndev++]=(struct pollfd){.fd=fd,.events=POLLIN};
    }
}

static void run_child(const char *label,const char *path,const char *arg,int gpu) {
    int fds[2];
    if (pipe2(fds,O_CLOEXEC)) stop("pipe");
    pid_t pid=fork();
    if (pid<0) stop("fork");
    if (!pid) {
        int null=open("/dev/null",O_RDWR);
        if (null<0 || dup2(null,0)<0 || dup2(fds[1],1)<0 || dup2(null,2)<0) _exit(125);
        if (gpu && render>=0 && dup2(render,3)<0) _exit(125);
        if (close_range(gpu && render>=0 ? 4 : 3,~0u,0)) _exit(125);
        if (setgroups(0,NULL) || setgid(1000) || setuid(1000) || prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) || chdir("/tmp/chronos")) _exit(125);
        char *env[]={"HOME=/tmp/chronos","TMPDIR=/tmp/chronos","PATH=/usr/bin:/bin","LC_ALL=C","LD_BIND_NOW=1","LD_LIBRARY_PATH=/lib64:/usr/lib64",NULL};
        char *args[]={(char *)path,(char *)arg,NULL};
        execve(path,args,env);_exit(126);
    }
    close(fds[1]);
    int status=0; int timed=0;
    for (int i=0;;++i) {
        pid_t got=waitpid(pid,&status,WNOHANG);
        if (got==pid) break;
        if (got<0 && errno!=EINTR) stop("wait");
        if (i==600) { kill(pid,SIGKILL); timed=1; }
        if (i>630) stop("child-stuck");
        usleep(100000);
    }
    char out[1024]={0};
    if (fcntl(fds[0],F_SETFL,O_NONBLOCK)<0) stop("nonblock");
    ssize_t got=read(fds[0],out,sizeof(out)-1); close(fds[0]);
    if (got>0) { char *save=NULL; for(char *p=strtok_r(out,"\n",&save);p;p=strtok_r(NULL,"\n",&save)) note("%s %s",label,p); }
    note("EXIT probe=%s status=%d signal=%d timed=%d",label,WIFEXITED(status)?WEXITSTATUS(status):-1,WIFSIGNALED(status)?WTERMSIG(status):0,timed);
}

int main(void) {
    isolate();
    for (int i=0; i<80 && access("/sys/class/drm/card0/dev",F_OK); i++) usleep(100000);
    graphics();
    inputs();
    run_child("CHROME","/opt/google/chrome/chrome","--version",0);
    run_child("LIBS","/sbin/elish04-check","libs",0);
    if (render>=0) run_child("GPU","/sbin/elish04-check","gpu",1);
    else note("GPU no-render-node");
    if (render>=0) close(render);
    note("READY input_nodes=%d only-event-classes no-Ash",ndev);
    unsigned seen=0;
    for (int i=0;i<900 && seen!=7;i++) {
        int ready=poll(events,ndev,100);
        if (ready<=0) continue;
        for (int j=0;j<ndev;j++) if (events[j].revents & POLLIN) {
            struct input_event ev;
            for (int k=0;k<64 && read(events[j].fd,&ev,sizeof(ev))==sizeof(ev);k++) {
                unsigned bit=ev.type==EV_KEY ? (ev.code>=BTN_MISC ? 4:1) : ev.type==EV_ABS ? 2:0;
                if (bit && !(seen&bit)) { seen|=bit; note("ACTIVITY kind=%s",bit==1?"key":bit==2?"absolute":"button"); }
            }
        }
    }
    for(int j=0;j<ndev;j++) close(events[j].fd);
    note("DONE classes=%u no-real-state no-reboot",seen);
    for (;;) pause();
}
