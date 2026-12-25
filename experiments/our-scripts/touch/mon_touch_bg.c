#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <linux/input.h>

static int read_nvt_irq(void) {
    FILE *f = fopen("/proc/interrupts", "r");
    char l[512]; int cnt = -1;
    while (f && fgets(l, sizeof(l), f)) {
        if (strstr(l, "NVT-ts")) { sscanf(l, "%d:", &cnt); int v; if (sscanf(l + strcspn(l, ":") + 1, "%d", &v)==1) cnt=v; break; }
    }
    if (f) fclose(f);
    return cnt;
}

int main(void) {
    FILE *out = fopen("/tmp/touch-mon.log", "w");
    int fd = open("/dev/input/event2", O_RDONLY | O_NONBLOCK);
    int pen_fd = open("/dev/input/event3", O_RDONLY | O_NONBLOCK);
    for (int sec = 0; sec < 60; sec++) {
        int ev_cnt = 0, ts_dn = 0, first_x = -1, first_y = -1;
        struct input_event ev[64];
        ssize_t n;
        while ((n = read(fd, ev, sizeof(ev))) > 0) {
            int c = n / sizeof(struct input_event);
            for (int i = 0; i < c; i++) {
                ev_cnt++;
                if (ev[i].code == ABS_MT_TRACKING_ID && ev[i].value >= 0) ts_dn++;
                if (ev[i].code == ABS_MT_POSITION_X && first_x < 0) first_x = ev[i].value;
                if (ev[i].code == ABS_MT_POSITION_Y && first_y < 0) first_y = ev[i].value;
            }
        }
        int pen_ev = 0;
        while ((n = read(pen_fd, ev, sizeof(ev))) > 0) pen_ev += n / sizeof(struct input_event);
        fprintf(out, "sec=%2d irq=%d ev=%d touch_down=%d pen_ev=%d xy=(%d,%d)\n", sec, read_nvt_irq(), ev_cnt, ts_dn, pen_ev, first_x, first_y);
        fflush(out);
        usleep(1000000);
    }
    fclose(out);
    close(fd);
    return 0;
}
