#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <dirent.h>
#include <errno.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/ioctl.h>
#include <net/if.h>
#include <netinet/in.h>
#include <arpa/inet.h>

static int wf(const char *p, const char *v) {
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) return -1;
    int r = write(fd, v, strlen(v));
    close(fd);
    return r;
}
static void md(const char *p) { mkdir(p, 0755); }

int main(void) {
    mkdir("/sys/kernel/config", 0755);
    mount("configfs", "/sys/kernel/config", "configfs", 0, NULL);

    const char *b = "/sys/kernel/config/usb_gadget/elishnet";
    md(b);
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
    symlink("/sys/kernel/config/usb_gadget/elishnet/functions/rndis.usb0", "/sys/kernel/config/usb_gadget/elishnet/configs/c.1/rndis.usb0");
    md("/sys/kernel/config/usb_gadget/elishnet/os_desc");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/use", "1");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/b_vendor_code", "0xcd");
    wf("/sys/kernel/config/usb_gadget/elishnet/os_desc/qw_sign", "MSFT100");
    symlink("/sys/kernel/config/usb_gadget/elishnet/configs/c.1", "/sys/kernel/config/usb_gadget/elishnet/os_desc/c.1");
    wf("/sys/kernel/config/usb_gadget/elishnet/UDC", "a600000.usb");

    sleep(3);
    int sfd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq ifr;
    memset(&ifr, 0, sizeof(ifr)); strncpy(ifr.ifr_name, "usb0", IFNAMSIZ-1);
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
    return 0;
}
