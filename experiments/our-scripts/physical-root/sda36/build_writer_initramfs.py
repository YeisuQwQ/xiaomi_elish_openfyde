from pathlib import Path
import subprocess, os, gzip, struct

code = r'''#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <net/if.h>
#include <arpa/inet.h>
#include <netinet/in.h>
#include <signal.h>

static void logk(const char *msg) {
    write(1, msg, strlen(msg)); write(1, "\n", 1);
    int fd = open("/dev/kmsg", O_WRONLY);
    if (fd >= 0) { dprintf(fd, "WRITER_INIT: %s\n", msg); close(fd); }
    int lf = open("/tmp/writer.log", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (lf >= 0) { write(lf, msg, strlen(msg)); write(lf, "\n", 1); close(lf); }
}

static void wfile(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) { write(fd, v, strlen(v)); close(fd); }
}
static void mdir(const char *p) { mkdir(p, 0755); }

static int cfg_gadget(const char *udc) {
    const char *base = "/sys/kernel/config/usb_gadget/elishnet";
    mdir("/sys/kernel/config/usb_gadget");
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    mdir(base);
    wfile("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209");
    wfile("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0x00");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "0x00");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "0x00");
    mdir("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "ELISHRNDIS1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishRAM");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishRNDIS");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "0xFA");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "RNDIS");
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0");
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/qw_sign", "MSFT100");
    mdir("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/UDC", udc);
    return 0;
}

static void bring_up_usb0(void) {
    int sfd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr));
    strncpy(ifr.ifr_name, "usb0", IFNAMSIZ-1);
    struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr;
    sin->sin_family = AF_INET;
    inet_pton(AF_INET, "10.77.0.1", &sin->sin_addr);
    ioctl(sfd, SIOCSIFADDR, &ifr);
    inet_pton(AF_INET, "255.255.255.0", &sin->sin_addr);
    ioctl(sfd, SIOCSIFNETMASK, &ifr);
    ioctl(sfd, SIOCGIFFLAGS, &ifr);
    ifr.ifr_flags |= IFF_UP | IFF_RUNNING;
    ioctl(sfd, SIOCSIFFLAGS, &ifr);
    close(sfd);
}

int main(void) {
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);
    logk("=== MINIMAL RNDIS BLOCK WRITER STARTED ===");

    // Load UFS modules directly via SYS_finit_module (number 273 on arm64)
    {
        const char *mp[3] = {"/lib/modules/ufshcd-core.ko", "/lib/modules/ufshcd-pltfrm.ko", "/lib/modules/ufs-qcom.ko"};
        for (int i = 0; i < 3; i++) {
            int mfd = open(mp[i], O_RDONLY);
            if (mfd >= 0) {
                long r = syscall(273, mfd, "", 0);
                char b[120]; snprintf(b, sizeof(b), "finit_module %s -> %ld (errno=%d)", mp[i], r, errno); logk(b);
                close(mfd);
            } else {
                logk("module file not found!");
            }
        }
        sleep(3);
    }

    // 1. Find target physical block partition via /sys/class/block/*/uevent PARTNAME=linux or size == 138688512 sectors
    unsigned long target_sec = 0x1088700000ULL / 512ULL;
    int bmaj = -1, bmin = -1;
    char devname[64] = "";
    for (int t = 0; t < 25 && bmaj < 0; t++) {
        DIR *d = opendir("/sys/class/block");
        if (d) {
            struct dirent *de;
            while ((de = readdir(d))) {
                if (strncmp(de->d_name, "sd", 2) != 0 && strncmp(de->d_name, "mmcblk", 6) != 0) continue;
                if (strstr(de->d_name, "boot") || strstr(de->d_name, "rpmb")) continue;
                char p[256];
                snprintf(p, sizeof(p), "/sys/class/block/%s/uevent", de->d_name);
                FILE *f = fopen(p, "r");
                char uev[1024] = {0}; int len = 0;
                if (f) { len = fread(uev, 1, sizeof(uev)-1, f); fclose(f); }
                int part_match = strstr(uev, "PARTNAME=linux\n") != NULL;
                snprintf(p, sizeof(p), "/sys/class/block/%s/size", de->d_name);
                f = fopen(p, "r"); unsigned long sec = 0;
                if (f) { fscanf(f, "%lu", &sec); fclose(f); }
                if (part_match || sec == target_sec) {
                    snprintf(p, sizeof(p), "/sys/class/block/%s/dev", de->d_name);
                    f = fopen(p, "r");
                    if (f) {
                        char dt[32]; fgets(dt, sizeof(dt), f); fclose(f);
                        sscanf(dt, "%d:%d", &bmaj, &bmin);
                        strncpy(devname, de->d_name, sizeof(devname)-1);
                    }
                    break;
                }
            }
            closedir(d);
        }
        if (bmaj < 0) { logk("Waiting for physical UFS linux partition..."); sleep(1); }
    }

    int blkfd = -1;
    if (bmaj > 0) {
        char mp[128]; snprintf(mp, sizeof(mp), "/dev/%s", devname);
        unlink(mp);
        if (mknod(mp, S_IFBLK | 0600, makedev(bmaj, bmin)) == 0) {
            blkfd = open(mp, O_RDWR, 0);
        }
        char m[256]; snprintf(m, sizeof(m), "OPENED PHYSICAL BLOCK %s (%d:%d) fd=%d", mp, bmaj, bmin, blkfd);
        logk(m);
    } else {
        logk("WARNING: Physical block not open yet (will retry per connection)");
    }

    // 2. Bring up RNDIS USB Gadget (loop until UDC binds)
    DIR *udc_dir = opendir("/sys/class/udc");
    char udc_name[128] = "";
    if (udc_dir) {
        struct dirent *de;
        while ((de = readdir(udc_dir))) { if (de->d_name[0] != '.') { strncpy(udc_name, de->d_name, sizeof(udc_name)-1); break; } }
        closedir(udc_dir);
    }
    if (udc_name[0]) {
        cfg_gadget(udc_name);
        char m[128]; snprintf(m, sizeof(m), "Configured RNDIS gadget on UDC %s", udc_name); logk(m);
    } else {
        logk("No UDC found!");
    }

    for (int i = 0; i < 10; i++) { sleep(1); bring_up_usb0(); }

    // 3. Listen on 0.0.0.0:9999 for raw block image bytes (protocol: [8-byte big-endian length] then raw data, write directly to block dev, reply "DONE")
    while (1) {
        int ls = socket(AF_INET, SOCK_STREAM, 0);
        int one = 1; setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
        struct sockaddr_in sa; memset(&sa, 0, sizeof(sa));
        sa.sin_family = AF_INET; sa.sin_addr.s_addr = htonl(INADDR_ANY); sa.sin_port = htons(9999);
        if (bind(ls, (struct sockaddr*)&sa, sizeof(sa)) < 0) { close(ls); sleep(2); continue; }
        listen(ls, 1);
        logk("Listening on port 9999 for raw image stream...");
        int cs = accept(ls, NULL, NULL);
        if (cs < 0) { close(ls); continue; }
        bring_up_usb0();
        logk("Client connected on port 9999!");

        // Open block device fresh if not open
        if (blkfd < 0) {
            // retry finding block
            for (int i = 0; i < 128; i++) {
                char dp[64], szp[128], up[128];
                snprintf(szp, sizeof(szp), "/sys/class/block/sd%c/size", 'a' + (i % 26));
                FILE *sf = fopen(szp, "r"); unsigned long sec = 0;
                if (sf) { fscanf(sf, "%lu", &sec); fclose(sf); }
                if (sec == target_sec) {
                    snprintf(dp, sizeof(dp), "/sys/class/block/sd%c/dev", 'a' + (i % 26));
                    FILE *df = fopen(dp, "r");
                    if (df) { char dt[32]; fgets(dt, sizeof(dt), df); fclose(df); int a=0,b=0; sscanf(dt, "%d:%d", &a, &b); snprintf(mp_unsafe(), 1, ""); char full[64]; snprintf(full, sizeof(full), "/dev/sd%c", 'a'+(i%26)); unlink(full); mknod(full, S_IFBLK|0600, makedev(a,b)); blkfd = open(full, O_RDWR, 0); }
                    break;
                }
            }
        }

        unsigned long long llen = 0;
        unsigned char lb[8];
        int got = 0;
        while (got < 8) { int r = read(cs, lb + got, 8 - got); if (r <= 0) break; got += r; }
        if (got == 8) {
            for (int i = 0; i < 8; i++) llen = (llen << 8) | lb[i];
            char m[128]; snprintf(m, sizeof(m), "Incoming raw payload length: %llu bytes", llen); logk(m);
            int outfd = blkfd;
            if (outfd < 0) { send(cs, "ERR_NO_BLK", 10, 0); close(cs); close(ls); continue; }
            lseek(outfd, 0, SEEK_SET);
            char buf[512 * 1024];
            unsigned long long written = 0;
            while (written < llen) {
                ssize_t n = recv(cs, buf, sizeof(buf), 0);
                if (n <= 0) break;
                ssize_t off = 0;
                while (off < n) { ssize_t w = write(outfd, buf + off, n - off); if (w <= 0) { logk("WRITE ERR!"); _exit(5); } off += w; }
                written += n;
            }
            fsync(outfd);
            sync();
            char m2[128]; snprintf(m2, sizeof(m2), "WROTE %llu bytes to physical linux partition!", written); logk(m2);
            send(cs, "FLASH_DONE_OK", 13, 0);
        }
        close(cs);
        close(ls);
    }
    return 0;
}
'''
# fix placeholder line
code = code.replace('snprintf(mp_unsafe(), 1, "");', '')
Path('/mnt/e/AI2/tmp/writer_init.c').write_text(code)

subprocess.run(['bash', '-c', 'rm -rf /tmp/wrd; mkdir -p /tmp/wrd/dev /tmp/wrd/proc /tmp/wrd/sys /tmp/wrd/tmp'], check=True)
r = subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/writer_init.c', '-o', '/tmp/wrd/init'], capture_output=True, text=True)
print('compile rc', r.returncode, r.stderr[:500])
assert r.returncode == 0

# Pack into cpio newc + gzip
out = bytearray()
ino = 1
subprocess.run(['bash', '-c', 'mkdir -p /tmp/wrd/lib/modules; cp /mnt/e/AI2/tmp/elish-r150-cable/ufs-modules/*.ko /tmp/wrd/lib/modules/'], check=True)
for p in sorted(Path('/tmp/wrd').rglob('*')):
    rel = str(p.relative_to('/tmp/wrd')).encode()
    if p.is_dir():
        mode = 0o40755; data_b = b''
    else:
        mode = 0o100755; data_b = p.read_bytes()
    nb = rel + b'\x00'
    hdr = ('070701' + f'{ino:08x}' + f'{mode:08x}' + f'{0:08x}' + f'{0:08x}' + f'{1:08x}' + f'{0:08x}' + f'{len(data_b):08x}' + f'{0:08x}' * 4 + f'{len(nb):08x}' + f'{0:08x}').encode()
    out.extend(hdr + nb)
    while len(out) % 4: out.append(0)
    out.extend(data_b)
    while len(out) % 4: out.append(0)
    ino += 1
nb = b'TRAILER!!!\x00'
out.extend(('070701' + '0'*32 + f'{len(nb):08x}' + '0'*8).encode() + nb)
while len(out) % 4: out.append(0)
out.extend(b'\x00' * 512)
gz = gzip.compress(bytes(out), compresslevel=6, mtime=0)
dst = Path('/mnt/e/AI2/tmp/elish-r150-cable/disk-install/writer-initramfs.cpio.gz')
dst.write_bytes(gz)
print('writer initramfs size:', len(gz))
