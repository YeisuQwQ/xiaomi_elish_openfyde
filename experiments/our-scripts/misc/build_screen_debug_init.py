from pathlib import Path
import subprocess, gzip, sys, os, shutil

# Self-contained C init that:
# 1) Mounts proc, sysfs, devtmpfs (also mounts devpts)
# 2) Opens /dev/fb0 and draws large text on screen with EVERY diagnostic step + kernel dmesg tail (via klogctl)
# 3) Configures RNDIS step-by-step, recording exact return values of every file write
# 4) Refreshes screen every 5 seconds with latest dmesg lines so user can photograph it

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
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/klog.h>
#include <linux/fb.h>

static void logk(const char *m) {
    int fd = open("/dev/kmsg", O_WRONLY);
    if (fd >= 0) { dprintf(fd, "SCRDBG: %s\n", m); close(fd); }
}

static void fb_puts(int row, const char *s) {
    int fd = open("/dev/fb0", O_RDWR);
    if (fd < 0) return;
    struct fb_var_screeninfo vi; struct fb_fix_screeninfo fi;
    if (ioctl(fd, FBIOGET_VSCREENINFO, &vi) < 0 || ioctl(fd, FBIOGET_FSCREENINFO, &fi) < 0) { close(fd); return; }
    int bpp = vi.bits_per_pixel / 8;
    size_t sz = (size_t)fi.line_length * vi.yres;
    unsigned char *m = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m == MAP_FAILED) { close(fd); return; }

    // Simple 5x7 bitmap for uppercase ASCII (compact font lookup via builtin table)
    static const unsigned char tbl[128][5] = {
        ['A']={0x7E,0x11,0x11,0x11,0x7E}, ['B']={0x7F,0x49,0x49,0x49,0x36}, ['C']={0x3E,0x41,0x41,0x41,0x22},
        ['D']={0x7F,0x41,0x41,0x22,0x1C}, ['E']={0x7F,0x49,0x49,0x49,0x41}, ['F']={0x7F,0x09,0x09,0x09,0x01},
        ['G']={0x3E,0x41,0x49,0x49,0x7A}, ['H']={0x7F,0x08,0x08,0x08,0x7F}, ['I']={0x00,0x41,0x7F,0x41,0x00},
        ['J']={0x20,0x40,0x41,0x3F,0x01}, ['K']={0x7F,0x08,0x14,0x22,0x41}, ['L']={0x7F,0x40,0x40,0x40,0x40},
        ['M']={0x7F,0x02,0x0C,0x10,0x7F}, ['N']={0x7F,0x04,0x08,0x10,0x7F}, ['O']={0x3E,0x41,0x41,0x41,0x3E},
        ['P']={0x7F,0x09,0x09,0x09,0x06}, ['Q']={0x3E,0x41,0x51,0x21,0x5E}, ['R']={0x7F,0x09,0x19,0x29,0x46},
        ['S']={0x46,0x49,0x49,0x49,0x31}, ['T']={0x01,0x01,0x7F,0x01,0x01}, ['U']={0x3F,0x40,0x40,0x40,0x3F},
        ['V']={0x1F,0x20,0x40,0x20,0x1F}, ['W']={0x3F,0x40,0x38,0x40,0x3F}, ['X']={0x63,0x14,0x08,0x14,0x63},
        ['Y']={0x07,0x08,0x70,0x08,0x07}, ['Z']={0x61,0x51,0x49,0x45,0x43},
        ['0']={0x3E,0x51,0x49,0x45,0x3E}, ['1']={0x00,0x42,0x7F,0x40,0x00}, ['2']={0x42,0x61,0x51,0x49,0x46},
        ['3']={0x21,0x41,0x45,0x4B,0x31}, ['4']={0x18,0x14,0x12,0x7F,0x10}, ['5']={0x27,0x45,0x45,0x45,0x39},
        ['6']={0x3C,0x4A,0x49,0x49,0x30}, ['7']={0x01,0x71,0x09,0x05,0x03}, ['8']={0x36,0x49,0x49,0x49,0x36},
        ['9']={0x06,0x49,0x49,0x29,0x1E}, ['.']={0x00,0x60,0x60,0x00,0x00}, [':']={0x00,0x36,0x36,0x00,0x00},
        ['-']={0x08,0x08,0x08,0x08,0x08}, ['/']={0x20,0x10,0x08,0x04,0x02}, ['=']={0x14,0x14,0x14,0x14,0x14},
        [' ']={0,0,0,0,0}, ['_']={0x40,0x40,0x40,0x40,0x40}, ['+']={0x08,0x08,0x3E,0x08,0x08},
        ['(']={0x00,0x1C,0x22,0x41,0x00}, [')']={0x00,0x41,0x22,0x1C,0x00}, ['[']={0x7F,0x41,0x41,0x41,0x00},
        [']']={0x00,0x41,0x41,0x7F,0x00}, ['<']={0x08,0x14,0x22,0x41,0x80}, ['>']={0x80,0x41,0x22,0x14,0x08},
        ['#']={0x14,0x7F,0x14,0x7F,0x14}, ['%']={0x23,0x13,0x08,0x64,0x62}, ['!']={0x00,0x00,0x5F,0x00,0x00},
        ['?']={0x02,0x01,0x51,0x09,0x06}, ['*']={0x14,0x08,0x3E,0x08,0x14}, [',']={0x00,0x50,0x30,0x00,0x00},
    };
    int scale = 3;
    int y0 = 40 + row * 44;
    for (int ci = 0; s[ci] && ci < 52; ci++) {
        unsigned char c = s[ci];
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c >= 128) continue;
        for (int col = 0; col < 5; col++) {
            for (int r = 0; r < 7; r++) {
                if (tbl[c][col] & (1 << r)) {
                    for (int sy = 0; sy < scale; sy++) {
                        for (int sx = 0; sx < scale; sx++) {
                            int px = 20 + ci*6*scale + col*scale + sx;
                            int py = y0 + r*scale + sy;
                            if (px < (int)vi.xres && py < (int)vi.yres) {
                                unsigned char *p = m + py * fi.line_length + px * bpp;
                                p[0] = 0xFF; p[1] = 0xFF; p[2] = 0xFF; // white
                            }
                        }
                    }
                }
            }
        }
    }
    munmap(m, sz);
    close(fd);
}

static void clear_screen(void) {
    int fd = open("/dev/fb0", O_RDWR);
    if (fd < 0) return;
    struct fb_fix_screeninfo fi; struct fb_var_screeninfo vi;
    ioctl(fd, FBIOGET_FSCREENINFO, &fi);
    ioctl(fd, FBIOGET_VSCREENINFO, &vi);
    size_t sz = (size_t)fi.line_length * vi.yres;
    unsigned char *m = mmap(NULL, sz, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (m != MAP_FAILED) { memset(m, 0, sz); munmap(m, sz); }
    close(fd);
}

static int wfile(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) { logk("wfile open FAIL"); return -errno; }
    ssize_t r = write(fd, v, strlen(v));
    close(fd);
    return (int)r;
}
static void mdir(const char *p) { mkdir(p, 0755); }

static char status_lines[12][256];

int main(void) {
    mount("proc", "/proc", "proc", 0, NULL);
    mount("sysfs", "/sys", "sysfs", 0, NULL);
    mount("devtmpfs", "/dev", "devtmpfs", 0, NULL);

    snprintf(status_lines[0], 256, "ELISH WRITER INIT ALIVE PID 1");
    snprintf(status_lines[1], 256, "STEP1 MOUNT PROC SYS DEV OK");

    // Check fb0 info
    int ffd = open("/dev/fb0", O_RDWR);
    int fb_ok = (ffd >= 0);
    if (ffd >= 0) close(ffd);

    mdir("/sys/kernel/config");
    int rm = mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);
    snprintf(status_lines[2], 256, "CONFIGFS MOUNT RC=%d ERR=%d FB=%d", rm, rm<0?errno:0, fb_ok);

    mdir("/sys/kernel/config/usb_gadget/elishnet");
    snprintf(status_lines[3], 256, "IDV=%d IDP=%d", wfile("/sys/kernel/config/usb_gadget/elishnet/idVendor", "0x1209"), wfile("/sys/kernel/config/usb_gadget/elishnet/idProduct", "0x0020"));
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceClass", "0xef");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceSubClass", "4");
    wfile("/sys/kernel/config/usb_gadget/elishnet/bDeviceProtocol", "1");
    mdir("/sys/kernel/config/usb_gadget/elishnet/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/serialnumber", "ELISHRNDIS1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/manufacturer", "ElishRAM");
    wfile("/sys/kernel/config/usb_gadget/elishnet/strings/0x409/product", "ElishRNDIS");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/bmAttributes", "0x80");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/MaxPower", "0xFA");
    mdir("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409");
    wfile("/sys/kernel/config/usb_gadget/elishnet/configs/c.1/strings/0x409/configuration", "RNDIS");
    int rf_mk = mkdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", 0755);
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/qw_sign", "MSFT100");
    snprintf(status_lines[4], 256, "RNDIS MKDIR=%d ERR=%d", rf_mk, rf_mk<0?errno:0);
    mdir("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/compatible_id", "RNDIS");
    wfile("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id", "5162001");
    int sl1 = symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    mdir("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wfile("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    int sl2 = symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    int udc_rc = wfile("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb");
    snprintf(status_lines[5], 256, "SYMLINK %d %d UDCW=%d E=%d", sl1, sl2, udc_rc, udc_rc<0?errno:0);

    // Also print UDC dir entries & usb controller driver state
    DIR *udcd = opendir("/sys/class/udc");
    char udc_list[200] = "UDCS: ";
    if (udcd) {
        struct dirent *de;
        while ((de = readdir(udcd))) { if (de->d_name[0] != '.') { strcat(udc_list, de->d_name); strcat(udc_list, " "); } }
        closedir(udcd);
    }
    snprintf(status_lines[6], 256, "%s", udc_list);

    // Keep refreshing screen with last dmesg lines about dwc3/usb
    char *km = malloc(2 * 1024 * 1024);
    for (int loop = 0; loop < 200; loop++) {
        sleep(2);
        int kn = klogctl(3, km, 2*1024*1024 - 1);
        clear_screen();
        for (int i = 0; i <= 6; i++) fb_puts(i, status_lines[i]);
        int row = 8;
        if (kn > 0) {
            km[kn] = 0;
            // Collect lines containing usb/dwc3/udc/gadget
            char *save = NULL;
            char *line = strtok_r(km, "\n", &save);
            char last_lines[20][256];
            int cnt = 0;
            while (line) {
                if (strstr(line, "dwc3") || strstr(line, "udc") || strstr(line, "gadget") || strstr(line, "usb") || strstr(line, "SCRDBG")) {
                    int idx = cnt % 20;
                    snprintf(last_lines[idx], 256, "%s", line + (strlen(line) > 16 ? 16 : 0));
                    cnt++;
                }
                line = strtok_r(NULL, "\n", &save);
            }
            int start = cnt > 20 ? (cnt % 20) : 0;
            for (int i = 0; i < (cnt > 20 ? 20 : cnt) && row < 38; i++) {
                fb_puts(row++, last_lines[(start + i) % 20]);
            }
        }
        // Also bring up usb0 IP if present so ping test could work later
        int sfd = socket(AF_INET, SOCK_DGRAM, 0);
        if (sfd >= 0) {
            struct ifreq ifr; memset(&ifr, 0, sizeof(ifr)); strncpy(ifr.ifr_name, "usb0", IFNAMSIZ-1);
            struct sockaddr_in *sin = (struct sockaddr_in *)&ifr.ifr_addr; sin->sin_family = AF_INET;
            inet_pton(AF_INET, "10.77.0.1", &sin->sin_addr); ioctl(sfd, SIOCSIFADDR, &ifr);
            ioctl(sfd, SIOCGIFFLAGS, &ifr); ifr.ifr_flags |= IFF_UP; ioctl(sfd, SIOCSIFFLAGS, &ifr);
            close(sfd);
        }
    }
    return 0;
}
'''
code = code.replace('#include <linux/fb.h>', '#include <linux/fb.h>\n#include <sys/socket.h>\n#include <net/if.h>\n#include <netinet/in.h>\n#include <arpa/inet.h>')
Path('/mnt/e/AI2/tmp/screen_dbg.c').write_text(code)
r = subprocess.run(['aarch64-linux-gnu-gcc', '-static', '-O2', '-w', '/mnt/e/AI2/tmp/screen_dbg.c', '-o', '/home/yeisu/screen_dbg_bin'], capture_output=True, text=True)
print('compile rc', r.returncode, r.stderr[:500])
assert r.returncode == 0
