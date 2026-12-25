#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <dirent.h>

static void emit(int ufd, unsigned short type, unsigned short code, int value) {
    struct input_event ev;
    memset(&ev, 0, sizeof(ev));
    ev.type = type; ev.code = code; ev.value = value;
    if (write(ufd, &ev, sizeof(ev)) < 0) {}
}

int main(void) {
    umask(0);
    mkdir("/etc/udev/rules.d", 0755);
    FILE *rf = fopen("/etc/udev/rules.d/90-elis-ts-bridge.rules", "w");
    if (rf) {
        fprintf(rf, "SUBSYSTEM==\"input\", ATTRS{name}==\"ElisTouchScreen\", ENV{ID_INPUT_TOUCHSCREEN}=\"1\", ENV{ID_INPUT_TABLET}=\"1\"\n");
        fclose(rf);
        system("udevadm control --reload-rules >/dev/null 2>&1");
    }
    int src = -1;
    for (int i = 0; i < 60; i++) {
        DIR *d = opendir("/sys/class/input");
        if (d) {
            struct dirent *de;
            while ((de = readdir(d))) {
                if (strncmp(de->d_name, "event", 5) != 0) continue;
                char p[256], nm[128] = {0};
                snprintf(p, sizeof(p), "/sys/class/input/%s/device/name", de->d_name);
                FILE *f = fopen(p, "r");
                if (f) {
                    if (fgets(nm, sizeof(nm), f)) {
                        nm[strcspn(nm, "\r\n")] = 0;
                        if (!strcmp(nm, "NVTCapacitiveTouchScreen")) {
                            char devp[64]; snprintf(devp, sizeof(devp), "/dev/input/%s", de->d_name);
                            src = open(devp, O_RDONLY);
                        }
                    }
                    fclose(f);
                }
            }
            closedir(d);
        }
        if (src >= 0) break;
        usleep(500000);
    }
    if (src < 0) return 1;
    ioctl(src, EVIOCGRAB, 1);
    int ufd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
    if (ufd < 0) return 1;
    ioctl(ufd, UI_SET_EVBIT, EV_SYN); ioctl(ufd, UI_SET_EVBIT, EV_ABS); ioctl(ufd, UI_SET_EVBIT, EV_KEY);
    ioctl(ufd, UI_SET_KEYBIT, BTN_TOUCH);
    ioctl(ufd, UI_SET_ABSBIT, ABS_X); ioctl(ufd, UI_SET_ABSBIT, ABS_Y);
    ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_X); ioctl(ufd, UI_SET_ABSBIT, ABS_MT_POSITION_Y); ioctl(ufd, UI_SET_ABSBIT, ABS_MT_TRACKING_ID);
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_X, .absinfo = { .minimum = 0, .maximum = 1599, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_POSITION_Y, .absinfo = { .minimum = 0, .maximum = 2559, .resolution = 10 } });
    ioctl(ufd, UI_ABS_SETUP, &(struct uinput_abs_setup){ .code = ABS_MT_TRACKING_ID, .absinfo = { .minimum = 0, .maximum = 65535 } });
    struct uinput_setup us; memset(&us, 0, sizeof(us));
    snprintf(us.name, UINPUT_MAX_NAME_SIZE, "ElisTouchScreen");
    us.id.bustype = BUS_USB; us.id.vendor = 0x04f3; us.id.product = 0x2516; us.id.version = 1;
    ioctl(ufd, UI_DEV_SETUP, &us); ioctl(ufd, UI_DEV_CREATE);
    sleep(1);
    system("for e in /sys/class/input/event*; do if grep -q '^ElisTouchScreen' $e/device/name 2>/dev/null; then udevadm trigger --action=change $e >/dev/null 2>&1; fi; done");
    int down = 0, tid = 10, cur_x = 0, cur_y = 0;
    struct input_event ev[64];
    for (;;) {
        ssize_t n = read(src, ev, sizeof(ev));
        if (n <= 0) { usleep(5000); continue; }
        int cnt = n / sizeof(struct input_event);
        int has_syn = 0;
        for (int i = 0; i < cnt; i++) {
            struct input_event *e = &ev[i];
            if (e->type == EV_ABS && e->code == ABS_MT_TRACKING_ID) {
                if (e->value < 0) { if (down) { emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, -1); emit(ufd, EV_KEY, BTN_TOUCH, 0); down = 0; } }
                else { if (!down) { emit(ufd, EV_KEY, BTN_TOUCH, 1); tid++; emit(ufd, EV_ABS, ABS_MT_TRACKING_ID, tid); down = 1; } }
            } else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_X) { cur_x = e->value; if (down) { emit(ufd, EV_ABS, ABS_X, cur_x); emit(ufd, EV_ABS, ABS_MT_POSITION_X, cur_x); } }
            else if (e->type == EV_ABS && e->code == ABS_MT_POSITION_Y) { cur_y = e->value; if (down) { emit(ufd, EV_ABS, ABS_Y, cur_y); emit(ufd, EV_ABS, ABS_MT_POSITION_Y, cur_y); } }
            else if (e->type == EV_SYN && e->code == SYN_REPORT) has_syn = 1;
        }
        if (has_syn) emit(ufd, EV_SYN, SYN_REPORT, 0);
    }
    return 0;
}
