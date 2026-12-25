#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <linux/input.h>
#include <string.h>

int main(int argc, char **argv) {
    int fd = open(argv[1], O_RDONLY | O_NONBLOCK);
    if (fd < 0) { perror("open"); return 1; }
    /* get exclusive grab briefly? No, grab would block chrome, just read non-exclusive */
    char name[128] = {0};
    ioctl(fd, EVIOCGNAME(sizeof(name)), name);
    printf("DEVICE %s name='%s'\n", argv[1], name);
    struct input_event ev[64];
    int total_ev = 0, syn_report = 0, abs_x = 0, abs_y = 0;
    int min_x = 999999, max_x = -1, min_y = 999999, max_y = -1;
    struct timeval t0, t1;
    gettimeofday(&t0, NULL);
    while (1) {
        ssize_t n = read(fd, ev, sizeof(ev));
        if (n > 0) {
            int cnt = n / sizeof(struct input_event);
            total_ev += cnt;
            for (int i = 0; i < cnt; i++) {
                if (ev[i].type == EV_SYN && ev[i].code == SYN_REPORT) syn_report++;
                if (ev[i].type == EV_ABS) {
                    if (ev[i].code == ABS_MT_POSITION_X || ev[i].code == ABS_X) {
                        abs_x++;
                        if (ev[i].value < min_x) min_x = ev[i].value;
                        if (ev[i].value > max_x) max_x = ev[i].value;
                    }
                    if (ev[i].code == ABS_MT_POSITION_Y || ev[i].code == ABS_Y) {
                        abs_y++;
                        if (ev[i].value < min_y) min_y = ev[i].value;
                        if (ev[i].value > max_y) max_y = ev[i].value;
                    }
                }
            }
        }
        gettimeofday(&t1, NULL);
        if ((t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_usec - t0.tv_usec) / 1000 > 12000) break;
        usleep(20000);
    }
    printf("RESULT 12s total_events=%d SYN_REPORT=%d X_events=%d (range %d..%d) Y_events=%d (range %d..%d)\n",
           total_ev, syn_report, abs_x, min_x, max_x, abs_y, min_y, max_y);
    close(fd);
    return 0;
}
