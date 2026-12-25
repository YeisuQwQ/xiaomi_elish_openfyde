export PATH=/usr/bin:/bin:/usr/sbin:/sbin
echo "=== touch_device_manager lines in ui.LATEST ==="
grep -E "touch_device|Touch|touch" /var/log/ui/ui.LATEST | grep -vE "Method call|interface:|signature:|member:|string |chrome://" | head -n 30
echo "=== evdev touch axis info via python C helper ==="
cat > /tmp/cap.c <<'EOF'
#include <stdio.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <linux/input.h>
int main(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        int fd = open(argv[i], O_RDONLY);
        if (fd < 0) continue;
        char name[128]={0}; ioctl(fd, EVIOCGNAME(sizeof(name)), name);
        int is_ts = 0;
        unsigned long bits[16] = {0};
        ioctl(fd, EVIOCGBIT(0, sizeof(bits)), bits);
        for (int k = 0; k < 64; k++) if (bits[k/64] & (1UL << (k%64))) { if (k == EV_ABS) is_ts |= 1; }
        struct input_absinfo abs_x, abs_y;
        ioctl(fd, EVIOCGABS(ABS_X), &abs_x);
        ioctl(fd, EVIOCGABS(ABS_Y), &abs_y);
        ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &abs_x);
        printf("%s '%s' ABS_X max=%d ABS_MT_X max=%d abs_y_max: ", argv[i], name, abs_x.maximum, abs_x.maximum);
        ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &abs_y);
        printf("MT_Y max=%d\n", abs_y.maximum);
        close(fd);
    }
}
EOF
EOF
