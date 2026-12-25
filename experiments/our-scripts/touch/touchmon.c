
#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/time.h>
#include <linux/input.h>
int main(void) {
    int fd = open("/dev/input/event2", O_RDONLY | O_NONBLOCK);
    if (fd < 0) return 1;
    struct input_event ev[64];
    int frames = 0, syn = 0;
    struct timeval t0, t1;
    gettimeofday(&t0, NULL);
    while (1) {
        ssize_t n = read(fd, ev, sizeof(ev));
        if (n > 0) { frames++; for (int i=0;i<n/sizeof(ev[0]);i++) if (ev[i].type==EV_SYN) syn++; }
        gettimeofday(&t1, NULL);
        if ((t1.tv_sec - t0.tv_sec)*1000000 + (t1.tv_usec - t0.tv_usec) > 8000000) break;
        usleep(50000);
    }
    printf("TOUCH_TEST_8s: read_batches=%d SYN_events=%d\n", frames, syn);
    return 0;
}
