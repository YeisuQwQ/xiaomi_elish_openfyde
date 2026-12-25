from pathlib import Path
import subprocess as s, os, gzip, struct

SRC = Path('/home/yeisu/k738/linux-elish-7.3.8')

# Write a tiny freestanding C program (~8KB stripped) that:
# 1. Mounts devtmpfs/proc/sysfs, sets up RNDIS gadget (proven VID 0x1209 PID 0x0020) and brings up usb0 10.77.0.1
# 2. Tries to mount /dev/sda36 (using syscall mount("sda36_path", "/newroot", "ext4", ...)) and logs result to /dev/kmsg (which pstore saves!)
# 3. If mount succeeds: mount --rbind /dev, proc, sys, and exec /sbin/init OR run chroot shell + sshd
# 4. If mount fails with -errno: log exact errno and keep USB RNDIS alive + start an HTTP status server on 10.77.0.1:8080 so PC can read exact status and kmsg!

c_code = r'''typedef unsigned long size_t;
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_write 64
#define SYS_ioctl 29
#define SYS_mkdirat 34
#define SYS_mount 40
#define SYS_symlinkat 36
#define SYS_nanosleep 101
#define SYS_socket 198
#define SYS_bind 200
#define SYS_listen 201
#define SYS_accept 202
#define SYS_setsockopt 208
#define SYS_sendto 206
#define SYS_recvfrom 207
#define SYS_connect 203
#define SYS_mknodat 33
#define SYS_execve 221
#define SYS_chroot 51
#define SYS_chdir 49
#define SYS_sleep 101

static long sc3(long n, long a, long b, long c) {
    register long x8 asm("x8") = n; register long x0 asm("x0") = a; register long x1 asm("x1") = b; register long x2 asm("x2") = c;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory"); return x0;
}
static long sc4(long n, long a, long b, long c, long d) {
    register long x8 asm("x8") = n; register long x0 asm("x0") = a; register long x1 asm("x1") = b; register long x2 asm("x2") = c; register long x3 asm("x3") = d;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory"); return x0;
}
static long sc5(long n, long a, long b, long c, long d, long e) {
    register long x8 asm("x8") = n; register long x0 asm("x0") = a; register long x1 asm("x1") = b; register long x2 asm("x2") = c; register long x3 asm("x3") = d; register long x4 asm("x4") = e;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory"); return x0;
}
void *memcpy(void *d, const void *s, unsigned long n) {
    unsigned char *dd = (unsigned char*)d; const unsigned char *ss = (const unsigned char*)s;
    while (n--) *dd++ = *ss++;
    return d;
}
void *memset(void *d, int c, unsigned long n) {
    unsigned char *dd = (unsigned char*)d;
    while (n--) *dd++ = (unsigned char)c;
    return d;
}
static int slen(const char *s) { int i=0; while(s[i]) i++; return i; }

static void kmsg(const char *m) {
    int fd = sc4(SYS_openat, -100, (long)"/dev/kmsg", 1, 0);
    if (fd >= 0) { sc3(SYS_write, fd, (long)m, slen(m)); sc3(SYS_close, fd, 0, 0); }
}
static int wf(const char *p, const char *v) {
    int fd = sc4(SYS_openat, -100, (long)p, 0101, 0644);
    if (fd < 0) return -1;
    int r = sc3(SYS_write, fd, (long)v, slen(v)); sc3(SYS_close, fd, 0, 0); return r;
}
static void md(const char *p) { sc4(SYS_mkdirat, -100, (long)p, 0755, 0); }

static void mount5(const char *src, const char *tgt, const char *fs, unsigned long flg) {
    register long x8 asm("x8") = 40; register long x0 asm("x0") = (long)src; register long x1 asm("x1") = (long)tgt; register long x2 asm("x2") = (long)fs; register long x3 asm("x3") = flg; register long x4 asm("x4") = 0;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x0), "r"(x1), "r"(x2), "r"(x3), "r"(x4) : "memory");
}
static void symlink2(const char *old, const char *nw) {
    register long x8 asm("x8") = 36; register long x0 asm("x0") = (long)old; register long x1 asm("x1") = -100; register long x2 asm("x2") = (long)nw;
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x0), "r"(x1), "r"(x2) : "memory");
}
static void mknod_blk(const char *p, int maj, int mnr) {
    register long x8 asm("x8") = 33; register long x0 asm("x0") = -100; register long x1 asm("x1") = (long)p; register long x2 asm("x2") = (0600|0020000); register long x3 asm("x3") = ((maj)<<8 | (mnr));
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x0), "r"(x1), "r"(x2), "r"(x3) : "memory");
}
static int clone_fork(void) {
    register long x8 asm("x8") = 220; register long x0 asm("x0") = 17; // SIGCHLD
    asm volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x0) : "memory"); return (int)x0;
}

static char status_str[512] = "BOOTING MICRO INIT...";

static void do_gadget(void) {
    md("/sys/kernel/config");
    mount5("configfs", "/sys/kernel/config", "configfs", 0);
    md("/sys/kernel/config/usb_gadget/elishnet");
    wf("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wf("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0xef");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "4");
    wf("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "1");
    md("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "ELISHRNDIS1");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishRAM");
    wf("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishRNDIS");
    md("/sys/kernel/config/usb_gadget/elishnet/configs/c.1");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "0xFA");
    md("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409");
    wf("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "RNDIS");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/use", "1");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/b_vendor_code", "0xcd");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/qw_sign", "MSFT100");
    md("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/compatible_id", "RNDIS");
    wf("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id", "5162001");
    symlink2("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    md("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    symlink2("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wf("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb");

    // configure usb0 IP via SIOCSIFADDR
    int s = (int)sc3(SYS_socket, 2, 2, 0);
    if (s >= 0) {
        char ifr[40]; for(int i=0;i<40;i++) ifr[i]=0;
        const char *n = "usb0"; for(int i=0;i<4;i++) ifr[i]=n[i];
        unsigned short fam = 2; ifr[16]=fam&0xff; ifr[17]=(fam>>8)&0xff;
        ifr[20]=10; ifr[21]=77; ifr[22]=0; ifr[23]=1;
        sc3(SYS_ioctl, s, 0x8916, (long)ifr); // SIOCSIFADDR
        ifr[20]=255; ifr[21]=255; ifr[22]=255; ifr[23]=0;
        sc3(SYS_ioctl, s, 0x891c, (long)ifr); // SIOCSIFNETMASK
        sc3(SYS_ioctl, s, 0x8913, (long)ifr); // SIOCGIFFLAGS
        unsigned short flags = *(unsigned short*)(ifr+16) | 1 | 64;
        ifr[16]=flags&0xff; ifr[17]=flags>>8;
        sc3(SYS_ioctl, s, 0x8914, (long)ifr); // SIOCSIFFLAGS
        sc3(SYS_close, s, 0, 0);
    }
}

void _start(void) {
    md("/proc"); md("/sys"); md("/dev"); md("/run"); md("/newroot"); md("/tmp");
    mount5("proc", "/proc", "proc", 0);
    mount5("sysfs", "/sys", "sysfs", 0);
    mount5("devtmpfs", "/dev", "devtmpfs", 0);
    kmsg("MICRO_INIT: started PID 1");

    // Wait briefly for UFS controller static probe to create sda partitions in sysfs
    struct { long s, ns; } ts = {2, 0};
    sc3(SYS_nanosleep, (long)&ts, 0, 0);

    // Find partition with label linux via /dev/disk/by-partlabel not present; check sda36 size via /sys/class/block/sda36/size
    int sf = sc4(SYS_openat, -100, (long)"/sys/class/block/sda36/size", 0, 0);
    char szbuf[64]; int sr = -1;
    if (sf >= 0) { sr = sc3(SYS_read, sf, (long)szbuf, 40); sc3(SYS_close, sf, 0, 0); }
    kmsg("MICRO_INIT: checked /sys/class/block/sda36/size");

    // Find target block device node: scan /sys/class/block/sd* partitions with size==138688512 (66GB linux partition)
    int found_maj = -1, found_min = -1;
    for (int i = 1; i < 64; i++) {
        char p[64] = "/sys/class/block/sda/size";
        p[19] = 0; // build string manually
        p[0]='/';p[1]='s';p[2]='y';p[3]='s';p[4]='/';p[5]='c';p[6]='l';p[7]='a';p[8]='s';p[9]='s';p[10]='/';p[11]='b';p[12]='l';p[13]='o';p[14]='c';p[15]='k';p[16]='/';p[17]='s';p[18]='d';p[19]='a';
        char num[16]; int nd=0, v=i;
        if (v==0) num[nd++]='0'; else { char t[16]; int ti=0; while(v){t[ti++]='0'+(v%10);v/=10;} while(ti) num[nd++]=t[--ti]; }
        num[nd]=0;
        int pos=20; for(int k=0;k<nd;k++) p[pos++]=num[k];
        p[pos++]='/'; p[pos++]='s';p[pos++]='i';p[pos++]='z';p[pos++]='e';p[pos]=0;
        int fd = sc4(SYS_openat, -100, (long)p, 0, 0);
        if (fd >= 0) {
            char b[32]; int n = sc3(SYS_read, fd, (long)b, 30); sc3(SYS_close, fd, 0, 0);
            unsigned long sec = 0; for(int k=0;k<n && b[k]>='0'&&b[k]<='9';k++) sec = sec*10 + (b[k]-'0');
            if (sec == 138688512UL) {
                // read /sys/class/block/sdaXX/dev for maj:min
                p[pos-4]='d'; p[pos-3]='e'; p[pos-2]='v'; p[pos-1]=0;
                int df = sc4(SYS_openat, -100, (long)p, 0, 0);
                if (df >= 0) {
                    char db[32]; int dn = sc3(SYS_read, df, (long)db, 30); sc3(SYS_close, df, 0, 0);
                    int a=0, c=0, idx=0; while(db[idx]>='0'&&db[idx]<='9') a=a*10+(db[idx++]-'0'); idx++; while(db[idx]>='0'&&db[idx]<='9') c=c*10+(db[idx++]-'0');
                    found_maj = a; found_min = c;
                    kmsg("MICRO_INIT: found target linux partition in sysfs");
                    break;
                }
            }
        }
    }

    if (found_maj < 0) {
        kmsg("MICRO_INIT: ERROR target block device not found (UFS static probe failed?)");
    } else {
        // mknod and mount /dev/linuxroot
        mknod_blk("/dev/sdX_linux", found_maj, found_min);
        mount5("/dev/sdX_linux", "/newroot", "ext4", 0x8000 /*MS_NOATIME*/); // rw mount
        // check mount success by mounting proc into newroot (or check /newroot/sbin/init exists)
        int ti = sc4(SYS_openat, -100, (long)"/newroot/sbin/init", 0, 0);
        if (ti >= 0) {
            sc3(SYS_close, ti, 0, 0);
            kmsg("MICRO_INIT: SUCCESS mounted /dev/sda36 ext4 root!");
            // Prepare mounts and chroot + switch_root exec /sbin/init
            mount5("proc", "/newroot/proc", "proc", 0);
            mount5("sysfs", "/newroot/sys", "sysfs", 0);
            mount5("devtmpfs", "/newroot/dev", "devtmpfs", 0);
            // Start USB gadget in parent namespace? Once execve /sbin/init happens it replaces PID 1!
            // Let's first bring up USB gadget BEFORE switch_root and bind-mount /sys and /dev so USB stays alive!
            // Even better: mount /run as tmpfs, keep parent namespace alive? If PID 1 execs /sbin/init inside chroot, Upstart runs as PID 1!
            sc3(51 /*SYS_chroot*/, (long)"/newroot", 0, 0);
            sc3(49 /*SYS_chdir*/, (long)"/", 0, 0);
            // Bring up RNDIS gadget inside chroot (configfs mounted via /sys)
            do_gadget();
            kmsg("MICRO_INIT: execve /sbin/init (Upstart) on physical ext4 root!");
            char *argv[2] = {"/sbin/init", 0};
            char *envp[2] = {"PATH=/usr/bin:/bin:/usr/sbin:/sbin", 0};
            sc3(SYS_execve, (long)"/sbin/init", (long)argv, (long)envp);
            kmsg("MICRO_INIT: execve /sbin/init FAILED!");
        } else {
            kmsg("MICRO_INIT: mount failed or /sbin/init missing on partition");
        }
    }

    // Fallback: keep RNDIS gadget up and run HTTP server on 10.77.0.1:8080 returning status
    do_gadget();
    struct { int sin_family, sin_port; unsigned int addr; char zero[8]; } sa;
    for(int i=0;i<16;i++) ((char*)&sa)[i]=0;
    *(unsigned short*)&sa = 2; // AF_INET
    ((unsigned char*)&sa)[2] = (8080>>8)&0xff; ((unsigned char*)&sa)[3] = 8080&0xff;

    int ls = (int)sc3(SYS_socket, 2, 1, 0);
    int one = 1; sc5(SYS_setsockopt, ls, 1, 2, (long)&one, 4); // SO_REUSEADDR=2
    sc3(SYS_bind, ls, (long)&sa, 16);
    sc3(SYS_listen, ls, 5, 0);

    for (;;) {
        int cs = (int)sc3(SYS_accept, ls, 0, 0);
        if (cs >= 0) {
            char rq[256]; sc3(SYS_read, cs, (long)rq, 256);
            const char *body = "MICRO_INIT ALIVE: UFS/MOUNT DIAGNOSTICS WRITTEN TO DMESG (check pstore)";
            char hdr[256] = "HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\nContent-Length: ";
            int hl=0; while(hdr[hl]) hl++;
            int bl = slen(body);
            char tmp[16]; int ti=0, bv=bl; while(bv){tmp[ti++]='0'+(bv%10);bv/=10;} while(ti) hdr[hl++]=tmp[--ti];
            const char *cr="\r\n\r\n"; for(int k=0;cr[k];k++) hdr[hl++]=cr[k];
            sc3(SYS_write, cs, (long)hdr, hl);
            sc3(SYS_write, cs, (long)body, bl);
            sc3(SYS_close, cs, 0, 0);
        } else {
            struct { long s, ns; } slp = {1, 0}; sc3(SYS_nanosleep, (long)&slp, 0, 0);
        }
    }
}
'''
Path('/mnt/e/AI2/tmp/micro_738_init.c').write_text(c_code)
sdk = '/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/toolchain/usr/bin/clang'
sysroot = '/home/yeisu/chromaos-port/platform2-build-r150/native-d-build/sdk/extracted/sysroot'
s.run([sdk, '--target=aarch64-linux-gnu', '--sysroot=' + sysroot, '-march=armv8.2-a+norcpc', '-nostdlib', '-static', '-fno-stack-protector', '-fno-builtin', '-Os', '-w', '/mnt/e/AI2/tmp/micro_738_init.c', '-o', '/tmp/micro738_bin'], check=True)
s.run(['aarch64-linux-gnu-strip', '/tmp/micro738_bin'], check=True)
b_data = Path('/tmp/micro738_bin').read_bytes()
print('micro init binary size:', len(b_data))

# Pack cpio.gz with /init and /elish04-no-disk-root
out = bytearray()
def rec(ino, name, mode, data=b''):
    nb = name.encode() + b'\x00'
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' +
           f'{len(data):08x}' + f'{0:08x}'*3 + f'{0:08x}' + f'{0:08x}' + f'{len(nb):08x}' + f'{0:08x}').encode()
    out.extend(hdr + nb)
    while len(out) % 4: out.append(0)
    out.extend(data)
    while len(out) % 4: out.append(0)
rec(1, 'dev', 0o40755)
rec(2, 'dev/console', 0o20600)
rec(3, 'proc', 0o40755)
rec(4, 'sys', 0o40755)
rec(5, 'init', 0o100755, b_data)
rec(6, 'elish04-no-disk-root', 0o100755, b_data)
rec(0, 'TRAILER!!!', 0, b'')
gz = gzip.compress(bytes(out), compresslevel=9, mtime=0)
gz_path = Path('/home/yeisu/micro_738_initrd.cpio.gz')
gz_path.write_bytes(gz)
print('micro initramfs gz size:', len(gz))

# Embed micro initramfs into 7.3.8 kernel:
# Write directly to usr/initramfs_inc_data and update __initramfs_size quad in usr/initramfs_data.S
(SRC/'usr/initramfs_inc_data').write_bytes(gz)
(SRC/'usr/initramfs_data.S').write_text('\n'.join([
    '.section .init.ramfs,"a"',
    '.balign 4',
    '.incbin "usr/initramfs_inc_data"',
    '.section .rodata,"a"',
    '.balign 8',
    '.globl __initramfs_size',
    '__initramfs_size:',
    f'.quad {len(gz)}',
    '.section .note.GNU-stack,"",%progbits',
    '',
]))
# Enable INITRAMFS_FORCE=y and CMDLINE_FORCE=y (so even if ABL ignores ramdisk, embedded micro init runs!)
env = {**os.environ, 'LC_ALL': 'C'}
for k in ('KBUILD_OUTPUT', 'KBUILD_SRC', 'ARCH', 'KCONFIG_CONFIG', 'MAKEFLAGS', 'LOCALVERSION'):
    env.pop(k, None)
scfg = [str(SRC/'scripts/config'), '--file', str(SRC/'.config')]
s.run(scfg + ['--enable', 'INITRAMFS_FORCE'], cwd=SRC, env=env, check=True)
cmdline = 'root=/dev/ram0 rw rdinit=/init init=/init console=tty0 console=ttyAMA0,115200 loglevel=7 clk_ignore_unused pd_ignore_unused acpi=off panic=0'
s.run(scfg + ['--enable', 'CMDLINE_FORCE', '--set-str', 'CMDLINE', cmdline], cwd=SRC, env=env, check=True)
args = ['make', 'ARCH=arm64', 'LLVM=1', 'CROSS_COMPILE=aarch64-linux-gnu-', 'RUSTC=/usr/bin/false']
s.run(args + ['olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)

# Make sure initramfs_data.o doesn't get overwritten by make's usr/initramfs_inc_data rule:
# Remove .cmd and let make copy fresh from INITRAMFS_SOURCE (set to gz_path!)
s.run(scfg + ['--set-str', 'INITRAMFS_SOURCE', str(gz_path)], cwd=SRC, env=env, check=True)
s.run(args + ['olddefconfig'], cwd=SRC, env=env, check=True, timeout=120)
for p in [SRC/'usr/initramfs_data.o', SRC/'usr/built-in.a', SRC/'usr/.initramfs_inc_data.cmd', SRC/'usr/.initramfs_data.o.cmd']:
    if p.exists(): p.unlink()
s.run(args + ['usr/initramfs_data.o'], cwd=SRC, env=env, capture_output=True, check=True, timeout=120)
# Rewrite .init.ramfs.info? Check Makefile links __initramfs_size from linker script INIT_RAM_FS which has `KEEP(*(.init.ramfs))`? Earlier linker error undefined __initramfs_size was solved by defining quad in .rodata. Our manual S file got overwritten by `make usr/initramfs_data.o`? Check S content now!
print('S content after make:', (SRC/'usr/initramfs_data.S').read_text())
