set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C
test "$(uname -r)" = '7.3.0-elish-arm64+'
test "$(cat /sys/class/net/usb0/address)" = '02:77:00:00:00:01'
ip -o -4 addr show dev usb0 | grep -q '10.77.0.1/24'
test -S /run/dbus/system_bus_socket
test -S /run/mojo/service_manager.sock
test -S /run/udev/control
mp=$(pgrep -x mojo_service_ma)
test "$(stat -c %s /proc/$mp/root/usr/lib64/libbase-core.so)" = 6698248
owned() {
    timeout 3 dbus-send --system --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.NameHasOwner string:"$1" | grep -q 'boolean true'
}
if [ ! -e /dev/rfkill ]; then
    IFS=: read -r maj min </sys/class/misc/rfkill/dev
    mknod /dev/rfkill c "$maj" "$min"
    chmod 0644 /dev/rfkill
fi
if [ ! -d /sys/class/net/wlan0 ]; then
    test -f /lib/firmware/ath11k/QCA6390/hw2.0/amss.bin
    test -f /lib/firmware/ath11k/QCA6390/hw2.0/board-2.bin
    test -f /lib/firmware/ath11k/QCA6390/hw2.0/m3.bin
    modprobe pci-pwrctrl-pwrseq
    modprobe ath11k_pci
    udevadm settle --timeout=4
fi
test -d /sys/class/net/wlan0/phy80211
test "$(basename "$(readlink /sys/class/net/wlan0/device/driver)")" = ath11k_pci
if ! owned fi.w1.wpa_supplicant1; then
    if pgrep -x wpa_supplicant >/dev/null; then exit 10; fi
    install -d -m 0750 -o wpa -g wpa /run/wpa_supplicant /var/lib/wpa_supplicant
    nsenter -t "$mp" -m -r -w -- /bin/sh -ec '
        export OPENSSL_CONF=/etc/ssl/openssl.cnf.compat
        setsid minijail0 -u wpa -g wpa -c 3000 -n -i --seccomp-bpf-binary /usr/share/policy/wpa_supplicant.bpf -- /usr/sbin/wpa_supplicant -u -s -O/run/wpa_supplicant </dev/null >/run/elish-ui/wpa.log 2>&1 &
    '
    sleep 1
fi
if ! owned org.chromium.flimflam; then
    if pgrep -x shill >/dev/null; then exit 11; fi
    install -d -m 0755 -o shill -g shill /run/shill /var/lib/shill /var/lib/shill/metrics /var/cache/shill
    install -d -m 0755 -o dhcp -g dhcp /run/dhcpcd /var/lib/dhcpcd /run/dhcpcd7 /var/lib/dhcpcd7
    install -d -m 0770 -o vpn -g vpn /run/ipsec /run/xl2tpd /run/wireguard
    mkdir -p /run/elish-ui/nonmanaged
    setsid nsenter -t "$mp" -m -r -w -- unshare -m /bin/sh -ec '
        mount --make-rprivate /
        mount --bind /run/elish-ui/nonmanaged /sys/class/net/usb0
        test ! -e /sys/class/net/usb0/uevent
        test -e /sys/class/net/wlan0/phy80211
        export SHILL_LOG_LEVEL=0 SHILL_LOG_SCOPES="wifi+device"
        exec /usr/share/cros/init/shill.sh --foreground
    ' </dev/null >/run/elish-ui/shill.log 2>&1 &
    sleep 3
fi
test -S /run/wpa_supplicant/wlan0
ip -o -4 addr show dev usb0 | grep -q '10.77.0.1/24'
timeout 4 dbus-send --system --print-reply --dest=org.chromium.flimflam / org.chromium.flimflam.Manager.GetProperties | awk '
    /^         string "/ {k=$2}
    k=="\"Devices\"" && /object path "\/device\/wlan0"/ {wlan=1}
    k=="\"Devices\"" && /object path "\/device\/usb0"/ {usb=1}
    k=="\"EnabledTechnologies\"" && /string "wifi"/ {wifi=1}
    k=="\"Services\"" && /object path "\/service\// {count++}
    END {printf "wlan0_managed=%d wifi_enabled=%d usb0_managed=%d visible_services=%d\n",wlan,wifi,usb,count; exit !(wlan && wifi && !usb)}'
